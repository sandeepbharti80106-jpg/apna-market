"""Customer Return Request REST API routes (/api/returns/*)."""

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.returns import ReturnCreateRequest, ReturnRequestResponse
from app.services.return_service import (
    create_customer_return_request,
    get_customer_return_detail,
    list_customer_returns,
    serialize_return_request,
)

router = APIRouter(prefix="/api/returns", tags=["Customer Returns"])


@router.get("", response_model=list[ReturnRequestResponse])
def customer_list_returns(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[dict]:
    rows = list_customer_returns(db, customer)
    return [serialize_return_request(r) for r in rows]


@router.get("/{return_id}", response_model=ReturnRequestResponse)
def customer_get_return(
    return_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    req = get_customer_return_detail(db, customer, return_id)
    return serialize_return_request(req)


@router.post("", response_model=ReturnRequestResponse, status_code=status.HTTP_201_CREATED)
async def customer_create_return(
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    """Create a product return request supporting either JSON or multipart FormData with images."""
    ct = (request.headers.get("content-type") or "").lower()
    evidence_files: list[UploadFile] = []

    if "application/json" in ct:
        try:
            raw_data = await request.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload.",
            ) from exc
        if not isinstance(raw_data, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid return request payload.",
            )
        try:
            parsed = ReturnCreateRequest(**raw_data)
        except ValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()) from exc
    else:
        form = await request.form()
        raw_fields = {
            "order_id": form.get("order_id"),
            "order_item_id": form.get("order_item_id"),
            "quantity": form.get("quantity"),
            "reason": form.get("reason"),
            "description": form.get("description") or None,
        }
        try:
            parsed = ReturnCreateRequest(**raw_fields)  # type: ignore[arg-type]
        except ValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()) from exc
        for val in form.getlist("evidence_images"):
            if isinstance(val, UploadFile) or (hasattr(val, "read") and getattr(val, "filename", "")):
                evidence_files.append(val)  # type: ignore[arg-type]

    created = await create_customer_return_request(
        db,
        customer=customer,
        order_id=parsed.order_id,
        order_item_id=parsed.order_item_id,
        quantity=parsed.quantity,
        reason=parsed.reason,
        description=parsed.description,
        evidence_files=evidence_files or None,
    )
    return serialize_return_request(created)
