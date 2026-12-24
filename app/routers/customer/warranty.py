"""Customer Product Registration & Warranty Claim REST APIs (/api/warranty/*)."""

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.warranty import (
    ProductRegisterCreateRequest,
    ProductRegistrationResponse,
    WarrantyClaimCreateRequest,
    WarrantyClaimResponse,
)
from app.services.warranty_service import (
    get_eligible_order_items_for_registration,
    list_customer_registrations,
    list_customer_warranty_claims,
    register_customer_product,
    serialize_claim,
    serialize_registration,
    submit_warranty_claim,
)

router = APIRouter(prefix="/api/warranty", tags=["Customer Warranty"])


@router.get("/eligible-items")
def customer_eligible_registration_items(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[dict]:
    items = get_eligible_order_items_for_registration(db, customer)
    return [
        {
            **it,
            "delivered_at": it["delivered_at"].isoformat(),
        }
        for it in items
    ]


@router.get("/registrations", response_model=list[ProductRegistrationResponse])
def customer_list_registrations(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[dict]:
    return [serialize_registration(r) for r in list_customer_registrations(db, customer)]


@router.post(
    "/registrations",
    response_model=ProductRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def customer_register_device(
    payload: ProductRegisterCreateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    reg = register_customer_product(
        db,
        customer=customer,
        order_id=payload.order_id,
        order_item_id=payload.order_item_id,
        serial_number=payload.serial_number,
    )
    return serialize_registration(reg)


@router.get("/claims", response_model=list[WarrantyClaimResponse])
def customer_list_warranty_claims(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[dict]:
    return [serialize_claim(c) for c in list_customer_warranty_claims(db, customer)]


@router.post(
    "/claims",
    response_model=WarrantyClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
async def customer_submit_warranty_claim(
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    """Create a warranty claim supporting JSON or multipart FormData with evidence images."""
    ct = (request.headers.get("content-type") or "").lower()
    evidence_files: list[UploadFile] = []

    if "application/json" in ct:
        try:
            raw = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload.") from exc
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="Invalid payload.")
        try:
            parsed = WarrantyClaimCreateRequest(**raw)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
    else:
        form = await request.form()
        try:
            parsed = WarrantyClaimCreateRequest(
                registration_id=form.get("registration_id"),  # type: ignore[arg-type]
                issue_title=form.get("issue_title"),  # type: ignore[arg-type]
                issue_description=form.get("issue_description"),  # type: ignore[arg-type]
            )
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        for val in form.getlist("evidence_images"):
            if isinstance(val, UploadFile) or (hasattr(val, "read") and getattr(val, "filename", "")):
                evidence_files.append(val)  # type: ignore[arg-type]

    claim = await submit_warranty_claim(
        db,
        customer=customer,
        registration_id=parsed.registration_id,
        issue_title=parsed.issue_title,
        issue_description=parsed.issue_description,
        evidence_files=evidence_files or None,
    )
    return serialize_claim(claim)
