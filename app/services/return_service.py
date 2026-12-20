"""Transactional Return & Refund Service for Customer, Shopkeeper, and Admin workflows."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import Product
from app.models.returns import (
    REFUND_METHODS,
    RETURN_ITEM_CONDITIONS,
    RETURN_REASONS,
    ReturnHistory,
    ReturnRequest,
)
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser, User
from app.services.inventory_service import adjust_product_stock
from app.services.payment_service import create_razorpay_gateway_refund
from app.services.settings_service import get_store_settings
from app.services.shopkeeper_service import get_shopkeeper_shop_ids
from app.utils.images import validate_and_save_image

ACTIVE_RETURN_STATUSES = {
    "requested",
    "approved",
    "pickup_scheduled",
    "item_received",
    "refund_processing",
}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _generate_return_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"AM-RET-{stamp}-{secrets.token_hex(3).upper()}"


def calculate_item_refund_amount(
    item: OrderItem,
    *,
    return_qty: int,
    prior_returned_qty: int = 0,
) -> Decimal:
    """Compute fair item-level refund strictly from immutable order item pricing (excludes shipping)."""
    if return_qty <= 0 or item.quantity <= 0:
        return Decimal("0.00")
    if return_qty + prior_returned_qty == item.quantity:
        # Avoid penny rounding drift across partial returns
        per_unit = (item.line_total / Decimal(item.quantity)).quantize(Decimal("0.01"))
        already_allocated = (per_unit * Decimal(prior_returned_qty)).quantize(Decimal("0.01"))
        remainder = (item.line_total - already_allocated).quantize(Decimal("0.01"))
        return max(Decimal("0.00"), min(item.line_total, remainder))
    per_unit = (item.line_total / Decimal(item.quantity)).quantize(Decimal("0.01"))
    return min(item.line_total, (per_unit * Decimal(return_qty)).quantize(Decimal("0.01")))


def _append_history(
    db: Session,
    *,
    return_request_id: int,
    status_val: str,
    actor_role: str,
    actor_id: int | None,
    actor_name: str,
    note: str | None = None,
) -> ReturnHistory:
    entry = ReturnHistory(
        return_request_id=return_request_id,
        status=status_val,
        actor_role=actor_role,
        actor_id=actor_id,
        actor_name=actor_name[:120],
        note=note[:1000] if note else None,
    )
    db.add(entry)
    return entry


def _return_query(db: Session):
    return db.query(ReturnRequest).options(
        joinedload(ReturnRequest.order),
        joinedload(ReturnRequest.order_item),
        joinedload(ReturnRequest.user),
        joinedload(ReturnRequest.product).joinedload(Product.images),
        joinedload(ReturnRequest.shop),
        joinedload(ReturnRequest.histories),
    )


def get_return_request_full(db: Session, return_id: int) -> ReturnRequest | None:
    return (
        _return_query(db)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .first()
    )


def serialize_return_request(req: ReturnRequest, *, include_refund_bank_details: bool = True) -> dict:
    order = req.order
    item = req.order_item
    customer = req.user
    product = req.product
    shop = req.shop
    product_image = None
    if item is not None:
        product_image = item.display_image_url
    elif product is not None:
        product_image = product.primary_image_url

    return {
        "id": req.id,
        "return_number": req.return_number,
        "order_id": req.order_id,
        "order_number": order.order_number if order else "",
        "payment_method": order.payment_method if order else "",
        "order_item_id": req.order_item_id,
        "user_id": req.user_id,
        "customer_name": customer.full_name if customer else "",
        "customer_email": customer.email if customer else "",
        "product_id": req.product_id,
        "product_name": item.product_name if item else (product.name if product else ""),
        "product_image_url": product_image,
        "shop_id": req.shop_id,
        "shop_name": (shop.name if shop else None) or (item.shop_name if item else None),
        "quantity": req.quantity,
        "reason": req.reason,
        "description": req.description,
        "evidence_images": req.evidence_images,
        "status": req.status,
        "rejection_reason": req.rejection_reason,
        "admin_notes": req.admin_notes,
        "shopkeeper_notes": req.shopkeeper_notes,
        "pickup_scheduled_at": req.pickup_scheduled_at,
        "pickup_partner_note": req.pickup_partner_note,
        "received_at": req.received_at,
        "item_condition": req.item_condition,
        "restocked": bool(req.restocked),
        "restocked_at": req.restocked_at,
        "restocked_by_role": req.restocked_by_role,
        "refund_amount": req.refund_amount,
        "refund_method": req.refund_method,
        "refund_status": req.refund_status,
        "refund_reference": req.refund_reference,
        "refund_upi_or_bank_details": (
            req.refund_upi_or_bank_details if include_refund_bank_details else None
        ),
        "refund_failure_reason": req.refund_failure_reason,
        "refund_initiated_at": req.refund_initiated_at,
        "refund_completed_at": req.refund_completed_at,
        "created_at": req.created_at,
        "updated_at": req.updated_at,
        "histories": [
            {
                "id": h.id,
                "status": h.status,
                "actor_role": h.actor_role,
                "actor_id": h.actor_id,
                "actor_name": h.actor_name,
                "note": h.note,
                "created_at": h.created_at,
            }
            for h in req.histories
        ],
    }


def _check_order_within_return_window(order: Order, return_window_days: int) -> tuple[bool, datetime | None]:
    ref_dt = _as_utc(order.delivered_at or order.updated_at or order.created_at)
    if ref_dt is None:
        return True, None
    deadline = ref_dt + timedelta(days=max(0, int(return_window_days)))
    return datetime.now(timezone.utc) <= deadline, deadline


def build_customer_item_return_eligibility(
    db: Session,
    *,
    orders: list[Order],
) -> tuple[dict[int, dict], dict[int, list[ReturnRequest]]]:
    """Compute per-order-item eligibility flags and return request map for My Order History."""
    store_settings = get_store_settings(db)
    window_days = int(store_settings.return_window_days)

    order_ids = [o.id for o in orders]
    returns_by_order: dict[int, list[ReturnRequest]] = {oid: [] for oid in order_ids}
    returns_by_item: dict[int, list[ReturnRequest]] = {}
    if order_ids:
        all_returns = (
            _return_query(db)
            .filter(ReturnRequest.order_id.in_(order_ids))
            .order_by(ReturnRequest.created_at.desc(), ReturnRequest.id.desc())
            .all()
        )
        for rr in all_returns:
            returns_by_order.setdefault(rr.order_id, []).append(rr)
            returns_by_item.setdefault(rr.order_item_id, []).append(rr)

    eligibility_map: dict[int, dict] = {}
    for order in orders:
        in_window, deadline = _check_order_within_return_window(order, window_days)
        for item in order.items:
            item_returns = returns_by_item.get(item.id, [])
            active_req = next((r for r in item_returns if r.status in ACTIVE_RETURN_STATUSES), None)
            committed_qty = sum(r.quantity for r in item_returns if r.status != "rejected")
            remaining_qty = max(0, item.quantity - committed_qty)
            is_returnable = item.return_policy_snapshot == "returnable"

            eligible = False
            blocked_reason = ""
            if order.order_status == "delivered":
                if not is_returnable:
                    blocked_reason = "non_returnable"
                elif not in_window:
                    blocked_reason = "window_expired"
                elif active_req is not None:
                    blocked_reason = "active_return_exists"
                elif remaining_qty <= 0:
                    blocked_reason = "fully_returned"
                else:
                    eligible = True

            eligibility_map[item.id] = {
                "eligible": eligible,
                "blocked_reason": blocked_reason,
                "is_returnable": is_returnable,
                "remaining_qty": remaining_qty,
                "window_days": window_days,
                "deadline": deadline,
                "active_return_number": active_req.return_number if active_req else None,
            }

    return eligibility_map, returns_by_order


async def create_customer_return_request(
    db: Session,
    *,
    customer: User,
    order_id: int,
    order_item_id: int,
    quantity: int,
    reason: str,
    description: str | None = None,
    evidence_files: list[UploadFile] | None = None,
) -> ReturnRequest:
    """Validate ownership, return policy snapshot, window, quantity & duplicates, then create return."""
    if reason not in RETURN_REASONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid return reason selected.",
        )

    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == customer.id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    if order.order_status != "delivered":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Returns can only be requested for delivered orders.",
        )

    store_settings = get_store_settings(db)
    window_days = int(store_settings.return_window_days)
    in_window, _ = _check_order_within_return_window(order, window_days)
    if not in_window:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Return window of {window_days} day(s) has expired for this order.",
        )

    item = (
        db.query(OrderItem)
        .filter(OrderItem.id == order_item_id, OrderItem.order_id == order.id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordered product item not found in this order.",
        )

    if item.return_policy_snapshot != "returnable":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product was purchased under a Non-Returnable policy and cannot be returned.",
        )

    existing_returns = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.order_item_id == item.id)
        .all()
    )
    if any(r.status in ACTIVE_RETURN_STATUSES for r in existing_returns):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active return request already exists for this order item.",
        )

    prior_committed_qty = sum(r.quantity for r in existing_returns if r.status != "rejected")
    remaining_qty = item.quantity - prior_committed_qty
    if remaining_qty <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All purchased units of this item have already been returned.",
        )
    if quantity <= 0 or quantity > remaining_qty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid return quantity. Maximum returnable quantity is {remaining_qty}.",
        )

    saved_urls: list[str] = []
    if evidence_files:
        valid_files = [f for f in evidence_files if f and getattr(f, "filename", "")]
        if len(valid_files) > 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum 5 evidence images can be uploaded per return request.",
            )
        for uf in valid_files:
            saved_urls.append(await validate_and_save_image(uf, subfolder="returns"))

    refund_amt = calculate_item_refund_amount(
        item,
        return_qty=quantity,
        prior_returned_qty=prior_committed_qty,
    )
    default_method = "razorpay" if order.payment_method == "razorpay" else None

    req = ReturnRequest(
        return_number=_generate_return_number(),
        order_id=order.id,
        order_item_id=item.id,
        user_id=customer.id,
        product_id=item.product_id,
        shop_id=item.shop_id,
        quantity=quantity,
        reason=reason,
        description=description.strip() if description and description.strip() else None,
        evidence_images_json=json.dumps(saved_urls) if saved_urls else None,
        status="requested",
        refund_amount=refund_amt,
        refund_method=default_method,
        refund_status="pending",
    )
    db.add(req)
    db.flush()

    _append_history(
        db,
        return_request_id=req.id,
        status_val="requested",
        actor_role="customer",
        actor_id=customer.id,
        actor_name=customer.full_name,
        note=f"Return requested for {quantity} unit(s) ({reason.replace('_', ' ')}).",
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def list_customer_returns(db: Session, customer: User) -> list[ReturnRequest]:
    return (
        _return_query(db)
        .filter(ReturnRequest.user_id == customer.id)
        .order_by(ReturnRequest.created_at.desc(), ReturnRequest.id.desc())
        .all()
    )


def get_customer_return_detail(db: Session, customer: User, return_id: int) -> ReturnRequest:
    req = get_return_request_full(db, return_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    if req.user_id != customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this return request.",
        )
    return req


def list_admin_returns(
    db: Session,
    *,
    q: str | None = None,
    status_filter: str | None = None,
) -> list[ReturnRequest]:
    query = _return_query(db)
    if status_filter and status_filter.strip():
        query = query.filter(ReturnRequest.status == status_filter.strip())
    rows = query.order_by(ReturnRequest.created_at.desc(), ReturnRequest.id.desc()).all()
    if q and q.strip():
        needle = q.strip().lower()
        rows = [
            r
            for r in rows
            if needle in (r.return_number or "").lower()
            or needle in ((r.order.order_number if r.order else "") or "").lower()
            or needle in ((r.user.full_name if r.user else "") or "").lower()
            or needle in ((r.user.email if r.user else "") or "").lower()
            or needle in ((r.order_item.product_name if r.order_item else "") or "").lower()
            or needle in ((r.shop.name if r.shop else "") or "").lower()
        ]
    return rows


def admin_approve_return(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    note: str | None = None,
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    if req.status != "requested":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only 'requested' returns can be approved (current: '{req.status}').",
        )
    req.status = "approved"
    if note and note.strip():
        req.admin_notes = note.strip()
    _append_history(
        db,
        return_request_id=req.id,
        status_val="approved",
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        note=note.strip() if note and note.strip() else "Return approved by Admin.",
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def admin_reject_return(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    rejection_reason: str | None,
    note: str | None = None,
) -> ReturnRequest:
    reason_text = (rejection_reason or note or "").strip()
    if len(reason_text) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a clear rejection reason (at least 3 characters).",
        )
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    if req.status not in {"requested", "approved"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Return request cannot be rejected once status is '{req.status}'.",
        )
    req.status = "rejected"
    req.rejection_reason = reason_text[:500]
    if note and note.strip():
        req.admin_notes = note.strip()
    _append_history(
        db,
        return_request_id=req.id,
        status_val="rejected",
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        note=reason_text,
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def _schedule_pickup_shared(
    db: Session,
    *,
    req: ReturnRequest,
    actor_role: str,
    actor_id: int,
    actor_name: str,
    pickup_scheduled_at: datetime | None,
    pickup_partner_note: str | None,
) -> ReturnRequest:
    if req.status not in {"approved", "pickup_scheduled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Pickup can only be scheduled once approved (current: '{req.status}').",
        )
    req.status = "pickup_scheduled"
    req.pickup_scheduled_at = pickup_scheduled_at or datetime.now(timezone.utc) + timedelta(days=1)
    if pickup_partner_note and pickup_partner_note.strip():
        req.pickup_partner_note = pickup_partner_note.strip()[:255]
    _append_history(
        db,
        return_request_id=req.id,
        status_val="pickup_scheduled",
        actor_role=actor_role,
        actor_id=actor_id,
        actor_name=actor_name,
        note=req.pickup_partner_note or "Return pickup scheduled.",
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def _receive_item_shared(
    db: Session,
    *,
    req: ReturnRequest,
    actor_role: str,
    actor_id: int,
    actor_name: str,
    item_condition: str,
    note: str | None,
    admin_id: int | None = None,
    shopkeeper_id: int | None = None,
) -> ReturnRequest:
    if item_condition not in RETURN_ITEM_CONDITIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Item condition must be 'restockable' or 'damaged'.",
        )
    if req.status in {"item_received", "refund_processing", "refunded", "closed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Returned item receipt has already been recorded.",
        )
    if req.status not in {"approved", "pickup_scheduled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Item cannot be marked received from status '{req.status}'.",
        )

    now = datetime.now(timezone.utc)
    req.status = "item_received"
    req.received_at = now
    req.item_condition = item_condition

    if item_condition == "restockable":
        if not req.restocked:
            product = (
                db.query(Product)
                .filter(Product.id == req.product_id)
                .execution_options(populate_existing=True)
                .with_for_update()
                .first()
            )
            if product:
                adjust_product_stock(
                    db,
                    product=product,
                    quantity_delta=req.quantity,
                    change_type="return_restock",
                    note=f"Restocked {req.quantity} unit(s) on return {req.return_number}",
                    order_id=req.order_id,
                    admin_id=admin_id,
                    shopkeeper_id=shopkeeper_id,
                )
            req.restocked = True
            req.restocked_at = now
            req.restocked_by_role = actor_role
            history_note = f"Item received in restockable condition (+{req.quantity} stock restored)."
        else:
            history_note = "Item received (stock already restored earlier)."
    else:
        req.restocked = False
        history_note = "Item received in DAMAGED condition; inventory was not increased."

    if note and note.strip():
        history_note = f"{history_note} Note: {note.strip()}"
        if actor_role == "shopkeeper":
            req.shopkeeper_notes = note.strip()
        elif actor_role == "admin":
            req.admin_notes = note.strip()

    _append_history(
        db,
        return_request_id=req.id,
        status_val="item_received",
        actor_role=actor_role,
        actor_id=actor_id,
        actor_name=actor_name,
        note=history_note,
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def admin_schedule_pickup(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    pickup_scheduled_at: datetime | None,
    pickup_partner_note: str | None,
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    return _schedule_pickup_shared(
        db,
        req=req,
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        pickup_scheduled_at=pickup_scheduled_at,
        pickup_partner_note=pickup_partner_note,
    )


def admin_receive_return_item(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    item_condition: str,
    note: str | None = None,
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    return _receive_item_shared(
        db,
        req=req,
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        item_condition=item_condition,
        note=note,
        admin_id=admin.id,
    )


def admin_initiate_refund(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    refund_method: str | None = None,
    refund_reference: str | None = None,
    refund_upi_or_bank_details: str | None = None,
    note: str | None = None,
    idempotency_key: str | None = None,
    mark_completed: bool = True,
) -> ReturnRequest:
    """Admin-only idempotent refund processor for Razorpay (server API) and COD orders."""
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")

    if idempotency_key and req.refund_idempotency_key == idempotency_key and req.refund_status in {"processing", "completed"}:
        return get_return_request_full(db, req.id)  # type: ignore[return-value]

    if req.refund_status == "completed" or req.status in {"refunded", "closed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Refund has already been completed for this return request.",
        )

    if req.status not in {"item_received", "refund_processing"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund can only be initiated after the returned item is received (current: '{req.status}').",
        )

    if req.refund_amount <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refund amount must be greater than zero.",
        )

    order = db.query(Order).filter(Order.id == req.order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked order not found.")

    now = datetime.now(timezone.utc)
    if idempotency_key and not req.refund_idempotency_key:
        req.refund_idempotency_key = idempotency_key
    elif not req.refund_idempotency_key:
        req.refund_idempotency_key = f"ret-refund-{req.id}"

    if order.payment_method == "razorpay":
        if refund_method and refund_method != "razorpay":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Online Razorpay orders must use the Razorpay refund channel.",
            )
        payment = (
            db.query(Payment)
            .filter(
                Payment.order_id == order.id,
                Payment.gateway == "razorpay",
                Payment.gateway_payment_id.is_not(None),
                Payment.status.in_(("captured", "refunded")),
            )
            .order_by(Payment.id.desc())
            .first()
        )
        if not payment or not payment.gateway_payment_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No captured Razorpay payment reference found for this order.",
            )

        amount_paise = int((req.refund_amount * Decimal("100")).quantize(Decimal("1")))
        req.status = "refund_processing"
        req.refund_method = "razorpay"
        req.refund_status = "processing"
        req.refund_initiated_at = req.refund_initiated_at or now
        req.refund_processed_by_admin_id = admin.id
        req.refund_failure_reason = None
        if note and note.strip():
            req.admin_notes = note.strip()

        try:
            rzp_resp = create_razorpay_gateway_refund(
                razorpay_payment_id=payment.gateway_payment_id,
                amount_paise=amount_paise,
                notes={
                    "return_number": req.return_number,
                    "order_number": order.order_number,
                    "idempotency_key": req.refund_idempotency_key,
                },
            )
        except HTTPException:
            req.refund_status = "failed"
            req.refund_failure_reason = "Razorpay gateway unavailable or rejected refund request."
            _append_history(
                db,
                return_request_id=req.id,
                status_val="refund_processing",
                actor_role="admin",
                actor_id=admin.id,
                actor_name=admin.full_name,
                note=req.refund_failure_reason,
            )
            db.commit()
            raise
        except Exception as exc:
            req.refund_status = "failed"
            req.refund_failure_reason = str(exc)[:300]
            _append_history(
                db,
                return_request_id=req.id,
                status_val="refund_processing",
                actor_role="admin",
                actor_id=admin.id,
                actor_name=admin.full_name,
                note=f"Razorpay refund failed: {req.refund_failure_reason}",
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Razorpay refund failed: {req.refund_failure_reason}",
            ) from exc

        gw_refund_id = str(rzp_resp.get("id") or "").strip()
        gw_status = str(rzp_resp.get("status") or "").strip().lower()
        req.refund_reference = gw_refund_id or req.refund_reference
        payment.refund_id = gw_refund_id or payment.refund_id

        if gw_status == "processed":
            req.refund_status = "completed"
            req.status = "refunded"
            req.refund_completed_at = now
            payment.refund_status = "processed"
            payment.status = "refunded"
            history_note = f"Razorpay refund processed ({req.refund_reference})."
        elif gw_status == "failed":
            req.refund_status = "failed"
            req.refund_failure_reason = "Razorpay returned failed refund status."
            payment.refund_status = "failed"
            history_note = req.refund_failure_reason
        else:
            req.refund_status = "processing"
            req.status = "refund_processing"
            payment.refund_status = gw_status or "pending"
            history_note = f"Razorpay refund initiated and pending settlement ({req.refund_reference})."

        _append_history(
            db,
            return_request_id=req.id,
            status_val=req.status,
            actor_role="admin",
            actor_id=admin.id,
            actor_name=admin.full_name,
            note=history_note,
        )
        db.commit()
        return get_return_request_full(db, req.id)  # type: ignore[return-value]

    # COD refund channel (Cash or Bank/UPI)
    chosen_method = refund_method or "cod_cash"
    if chosen_method not in {"cod_cash", "cod_upi", "cod_bank"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="For COD orders, choose Cash Refund, COD UPI Refund, or COD Bank Transfer Refund.",
        )
    if chosen_method in {"cod_upi", "cod_bank"} and not (
        (refund_upi_or_bank_details and refund_upi_or_bank_details.strip())
        or req.refund_upi_or_bank_details
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide customer UPI ID or bank reference details for UPI/Bank COD refund.",
        )

    req.refund_method = chosen_method
    req.refund_initiated_at = req.refund_initiated_at or now
    req.refund_processed_by_admin_id = admin.id
    req.refund_failure_reason = None
    if refund_reference and refund_reference.strip():
        req.refund_reference = refund_reference.strip()[:150]
    if refund_upi_or_bank_details and refund_upi_or_bank_details.strip():
        req.refund_upi_or_bank_details = refund_upi_or_bank_details.strip()[:300]
    if note and note.strip():
        req.admin_notes = note.strip()

    if mark_completed:
        req.refund_status = "completed"
        req.status = "refunded"
        req.refund_completed_at = now
        history_msg = f"COD refund ({chosen_method}) completed."
    else:
        req.refund_status = "processing"
        req.status = "refund_processing"
        history_msg = f"COD refund ({chosen_method}) marked as processing."

    if req.refund_reference:
        history_msg += f" Ref: {req.refund_reference}"

    _append_history(
        db,
        return_request_id=req.id,
        status_val=req.status,
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        note=history_msg,
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def admin_mark_refund_completed(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    refund_reference: str | None = None,
    note: str | None = None,
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    if req.refund_status == "completed" or req.status in {"refunded", "closed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Refund has already been completed for this return request.",
        )
    if req.status != "refund_processing":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Initiate refund processing before marking refund completed.",
        )
    now = datetime.now(timezone.utc)
    if refund_reference and refund_reference.strip():
        req.refund_reference = refund_reference.strip()[:150]
    req.refund_status = "completed"
    req.status = "refunded"
    req.refund_completed_at = now
    req.refund_processed_by_admin_id = admin.id
    _append_history(
        db,
        return_request_id=req.id,
        status_val="refunded",
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        note=note.strip() if note and note.strip() else f"Refund marked completed ({req.refund_reference or req.refund_method or 'settled'}).",
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def admin_close_return(
    db: Session,
    *,
    admin: AdminUser,
    return_id: int,
    note: str | None = None,
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    if req.status not in {"refunded", "rejected", "item_received"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Return request cannot be closed from status '{req.status}'.",
        )
    req.status = "closed"
    _append_history(
        db,
        return_request_id=req.id,
        status_val="closed",
        actor_role="admin",
        actor_id=admin.id,
        actor_name=admin.full_name,
        note=note.strip() if note and note.strip() else "Return closed by Admin.",
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def list_shopkeeper_returns(
    db: Session,
    shopkeeper: Shopkeeper,
    *,
    status_filter: str | None = None,
) -> list[ReturnRequest]:
    owned_ids = get_shopkeeper_shop_ids(db, shopkeeper.id)
    if not owned_ids:
        return []
    query = _return_query(db).filter(ReturnRequest.shop_id.in_(owned_ids))
    if status_filter and status_filter.strip():
        query = query.filter(ReturnRequest.status == status_filter.strip())
    return query.order_by(ReturnRequest.created_at.desc(), ReturnRequest.id.desc()).all()


def _lock_shopkeeper_owned_return(
    db: Session, shopkeeper: Shopkeeper, return_id: int
) -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .filter(ReturnRequest.id == return_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")
    owned_ids = set(get_shopkeeper_shop_ids(db, shopkeeper.id))
    if req.shop_id is None or req.shop_id not in owned_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access another shop's return requests.",
        )
    return req


def shopkeeper_add_return_note(
    db: Session,
    *,
    shopkeeper: Shopkeeper,
    return_id: int,
    note: str,
) -> ReturnRequest:
    req = _lock_shopkeeper_owned_return(db, shopkeeper, return_id)
    cleaned = note.strip()
    req.shopkeeper_notes = cleaned
    _append_history(
        db,
        return_request_id=req.id,
        status_val=req.status,
        actor_role="shopkeeper",
        actor_id=shopkeeper.id,
        actor_name=shopkeeper.business_name,
        note=cleaned,
    )
    db.commit()
    return get_return_request_full(db, req.id)  # type: ignore[return-value]


def shopkeeper_prepare_pickup(
    db: Session,
    *,
    shopkeeper: Shopkeeper,
    return_id: int,
    pickup_scheduled_at: datetime | None,
    pickup_partner_note: str | None,
) -> ReturnRequest:
    req = _lock_shopkeeper_owned_return(db, shopkeeper, return_id)
    return _schedule_pickup_shared(
        db,
        req=req,
        actor_role="shopkeeper",
        actor_id=shopkeeper.id,
        actor_name=shopkeeper.business_name,
        pickup_scheduled_at=pickup_scheduled_at,
        pickup_partner_note=pickup_partner_note,
    )


def shopkeeper_receive_return_item(
    db: Session,
    *,
    shopkeeper: Shopkeeper,
    return_id: int,
    item_condition: str,
    note: str | None = None,
) -> ReturnRequest:
    req = _lock_shopkeeper_owned_return(db, shopkeeper, return_id)
    return _receive_item_shared(
        db,
        req=req,
        actor_role="shopkeeper",
        actor_id=shopkeeper.id,
        actor_name=shopkeeper.business_name,
        item_condition=item_condition,
        note=note,
        shopkeeper_id=shopkeeper.id,
    )
