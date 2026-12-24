"""Product Registration and Warranty Claim management with strict server-side ownership & serial hashing."""

import calendar
from datetime import datetime, timezone
import hashlib
import hmac
import json
import secrets

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.models.warranty import (
    PRODUCT_REGISTRATION_STATUSES,
    WARRANTY_CLAIM_STATUSES,
    ProductRegistration,
    WarrantyClaim,
)
from app.utils.images import validate_and_save_image


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _add_months(dt: datetime, months: int) -> datetime:
    base = _as_utc(dt)
    if months <= 0:
        return base
    total_months = base.month - 1 + months
    year = base.year + total_months // 12
    month = total_months % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return base.replace(year=year, month=month, day=day)


def _hash_serial(product_id: int, raw_serial: str) -> tuple[str, str]:
    cleaned = "".join(raw_serial.strip().upper().split())
    if len(cleaned) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Serial number / product code must be at least 4 characters.",
        )
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"serial:{product_id}:{cleaned}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest, cleaned[-4:]


def _generate_code(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{secrets.token_hex(3).upper()}"


def serialize_registration(reg: ProductRegistration) -> dict:
    now = datetime.now(timezone.utc)
    exp = _as_utc(reg.warranty_expires_at)
    is_active = bool(
        reg.warranty_months > 0
        and exp >= now
        and reg.verification_status in ("pending", "verified")
    )
    return {
        "id": reg.id,
        "registration_number": reg.registration_number,
        "user_id": reg.user_id,
        "customer_name": reg.user.full_name if reg.user else "",
        "customer_email": reg.user.email if reg.user else "",
        "order_id": reg.order_id,
        "order_number": reg.order.order_number if reg.order else "",
        "order_item_id": reg.order_item_id,
        "product_id": reg.product_id,
        "product_name": (
            reg.order_item.product_name
            if reg.order_item
            else (reg.product.name if reg.product else "")
        ),
        "masked_serial": reg.masked_serial,
        "purchase_date": reg.purchase_date,
        "warranty_months": reg.warranty_months,
        "warranty_expires_at": reg.warranty_expires_at,
        "is_warranty_active": is_active,
        "verification_status": reg.verification_status,
        "admin_note": reg.admin_note,
        "created_at": reg.created_at,
    }


def serialize_claim(claim: WarrantyClaim) -> dict:
    reg = claim.registration
    return {
        "id": claim.id,
        "claim_number": claim.claim_number,
        "registration_id": claim.registration_id,
        "registration_number": reg.registration_number if reg else "",
        "masked_serial": reg.masked_serial if reg else "",
        "user_id": claim.user_id,
        "customer_name": claim.user.full_name if claim.user else "",
        "customer_email": claim.user.email if claim.user else "",
        "product_id": claim.product_id,
        "product_name": claim.product.name if claim.product else "",
        "issue_title": claim.issue_title,
        "issue_description": claim.issue_description,
        "evidence_images": claim.evidence_images,
        "status": claim.status,
        "admin_notes": claim.admin_notes,
        "resolved_at": claim.resolved_at,
        "created_at": claim.created_at,
        "updated_at": claim.updated_at,
    }


def get_eligible_order_items_for_registration(db: Session, customer: User) -> list[dict]:
    """Return delivered order items owned by customer with remaining registerable unit quota."""
    orders = (
        db.query(Order)
        .options(joinedload(Order.items).joinedload(OrderItem.product))
        .filter(Order.user_id == customer.id, Order.order_status == "delivered")
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )
    if not orders:
        return []

    existing_regs = (
        db.query(ProductRegistration)
        .filter(ProductRegistration.user_id == customer.id)
        .all()
    )
    count_by_item: dict[int, int] = {}
    for r in existing_regs:
        if r.verification_status != "rejected":
            count_by_item[r.order_item_id] = count_by_item.get(r.order_item_id, 0) + 1

    eligible: list[dict] = []
    for o in orders:
        for it in o.items:
            w_months = it.product.warranty_months if it.product else 12
            if w_months <= 0:
                continue
            used = count_by_item.get(it.id, 0)
            remaining = it.quantity - used
            if remaining > 0:
                eligible.append(
                    {
                        "order_id": o.id,
                        "order_number": o.order_number,
                        "order_item_id": it.id,
                        "product_id": it.product_id,
                        "product_name": it.product_name,
                        "remaining_units": remaining,
                        "warranty_months": w_months,
                        "delivered_at": o.delivered_at or o.created_at,
                    }
                )
    return eligible


def register_customer_product(
    db: Session,
    *,
    customer: User,
    order_id: int,
    order_item_id: int,
    serial_number: str,
) -> ProductRegistration:
    """Validate delivered order ownership, unit quota, and unique serial hash, then register gadget."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == customer.id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.order_status != "delivered":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only delivered orders can be registered for warranty.",
        )

    item = (
        db.query(OrderItem)
        .options(joinedload(OrderItem.product))
        .filter(OrderItem.id == order_item_id, OrderItem.order_id == order.id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordered product item not found in this order.",
        )

    warranty_months = int(item.product.warranty_months if item.product else 12)
    if warranty_months <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This item does not carry manufacturer/store warranty coverage.",
        )

    active_regs_for_item = (
        db.query(ProductRegistration)
        .filter(
            ProductRegistration.order_item_id == item.id,
            ProductRegistration.verification_status != "rejected",
        )
        .count()
    )
    if active_regs_for_item >= item.quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All purchased units for this order item are already registered.",
        )

    serial_hash, last4 = _hash_serial(item.product_id, serial_number)
    if (
        db.query(ProductRegistration.id)
        .filter(ProductRegistration.serial_number_hash == serial_hash)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This product serial number is already registered.",
        )

    purchase_dt = _as_utc(order.delivered_at or order.created_at)
    expiry_dt = _add_months(purchase_dt, warranty_months)

    reg = ProductRegistration(
        registration_number=_generate_code("AM-REG"),
        user_id=customer.id,
        order_id=order.id,
        order_item_id=item.id,
        product_id=item.product_id,
        serial_number_hash=serial_hash,
        serial_last4=last4,
        purchase_date=purchase_dt,
        warranty_months=warranty_months,
        warranty_expires_at=expiry_dt,
        verification_status="verified",
    )
    db.add(reg)
    db.commit()
    return (
        db.query(ProductRegistration)
        .options(
            joinedload(ProductRegistration.user),
            joinedload(ProductRegistration.order),
            joinedload(ProductRegistration.order_item),
            joinedload(ProductRegistration.product),
        )
        .filter(ProductRegistration.id == reg.id)
        .first()
    )  # type: ignore[return-value]


def list_customer_registrations(db: Session, customer: User) -> list[ProductRegistration]:
    return (
        db.query(ProductRegistration)
        .options(
            joinedload(ProductRegistration.user),
            joinedload(ProductRegistration.order),
            joinedload(ProductRegistration.order_item),
            joinedload(ProductRegistration.product),
        )
        .filter(ProductRegistration.user_id == customer.id)
        .order_by(ProductRegistration.created_at.desc(), ProductRegistration.id.desc())
        .all()
    )


async def submit_warranty_claim(
    db: Session,
    *,
    customer: User,
    registration_id: int,
    issue_title: str,
    issue_description: str,
    evidence_files: list[UploadFile] | None = None,
) -> WarrantyClaim:
    reg = (
        db.query(ProductRegistration)
        .options(joinedload(ProductRegistration.product))
        .filter(ProductRegistration.id == registration_id)
        .first()
    )
    if not reg:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Registered product not found.",
        )
    if reg.user_id != customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to submit a claim for another customer's device.",
        )
    if reg.verification_status == "rejected":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product registration was rejected by Admin.",
        )
    now = datetime.now(timezone.utc)
    if reg.warranty_months <= 0 or _as_utc(reg.warranty_expires_at) < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Warranty period has expired for this registered device.",
        )

    saved_urls: list[str] = []
    if evidence_files:
        valid_files = [f for f in evidence_files if f and getattr(f, "filename", "")]
        if len(valid_files) > 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum 5 evidence images are allowed.",
            )
        for uf in valid_files:
            saved_urls.append(await validate_and_save_image(uf, subfolder="warranty"))

    claim = WarrantyClaim(
        claim_number=_generate_code("AM-WRN"),
        registration_id=reg.id,
        user_id=customer.id,
        product_id=reg.product_id,
        issue_title=issue_title.strip(),
        issue_description=issue_description.strip(),
        evidence_images_json=json.dumps(saved_urls) if saved_urls else None,
        status="submitted",
    )
    db.add(claim)
    db.commit()
    return (
        db.query(WarrantyClaim)
        .options(
            joinedload(WarrantyClaim.registration),
            joinedload(WarrantyClaim.user),
            joinedload(WarrantyClaim.product),
        )
        .filter(WarrantyClaim.id == claim.id)
        .first()
    )  # type: ignore[return-value]


def list_customer_warranty_claims(db: Session, customer: User) -> list[WarrantyClaim]:
    return (
        db.query(WarrantyClaim)
        .options(
            joinedload(WarrantyClaim.registration),
            joinedload(WarrantyClaim.user),
            joinedload(WarrantyClaim.product),
        )
        .filter(WarrantyClaim.user_id == customer.id)
        .order_by(WarrantyClaim.created_at.desc(), WarrantyClaim.id.desc())
        .all()
    )


def admin_list_registrations(db: Session) -> list[ProductRegistration]:
    return (
        db.query(ProductRegistration)
        .options(
            joinedload(ProductRegistration.user),
            joinedload(ProductRegistration.order),
            joinedload(ProductRegistration.order_item),
            joinedload(ProductRegistration.product),
        )
        .order_by(ProductRegistration.created_at.desc(), ProductRegistration.id.desc())
        .all()
    )


def admin_verify_registration(
    db: Session,
    *,
    registration_id: int,
    verification_status: str,
    admin_note: str | None = None,
) -> ProductRegistration:
    if verification_status not in PRODUCT_REGISTRATION_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status.")
    reg = (
        db.query(ProductRegistration)
        .filter(ProductRegistration.id == registration_id)
        .first()
    )
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found.")
    reg.verification_status = verification_status
    if admin_note is not None:
        reg.admin_note = admin_note.strip() or None
    db.commit()
    return (
        db.query(ProductRegistration)
        .options(
            joinedload(ProductRegistration.user),
            joinedload(ProductRegistration.order),
            joinedload(ProductRegistration.order_item),
            joinedload(ProductRegistration.product),
        )
        .filter(ProductRegistration.id == reg.id)
        .first()
    )  # type: ignore[return-value]


def admin_list_warranty_claims(
    db: Session, *, status_filter: str | None = None
) -> list[WarrantyClaim]:
    q = db.query(WarrantyClaim).options(
        joinedload(WarrantyClaim.registration),
        joinedload(WarrantyClaim.user),
        joinedload(WarrantyClaim.product),
    )
    if status_filter and status_filter.strip():
        q = q.filter(WarrantyClaim.status == status_filter.strip())
    return q.order_by(WarrantyClaim.created_at.desc(), WarrantyClaim.id.desc()).all()


def admin_update_warranty_claim(
    db: Session,
    *,
    claim_id: int,
    status_val: str,
    admin_notes: str | None = None,
) -> WarrantyClaim:
    if status_val not in WARRANTY_CLAIM_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid claim status.")
    claim = db.query(WarrantyClaim).filter(WarrantyClaim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warranty claim not found.")
    claim.status = status_val
    if admin_notes is not None:
        claim.admin_notes = admin_notes.strip() or None
    if status_val in {"repaired", "replacement_scheduled", "rejected", "closed"}:
        claim.resolved_at = claim.resolved_at or datetime.now(timezone.utc)
    db.commit()
    return (
        db.query(WarrantyClaim)
        .options(
            joinedload(WarrantyClaim.registration),
            joinedload(WarrantyClaim.user),
            joinedload(WarrantyClaim.product),
        )
        .filter(WarrantyClaim.id == claim.id)
        .first()
    )  # type: ignore[return-value]
