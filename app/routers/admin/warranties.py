"""Admin Product Registration & Warranty Claims API (/api/admin/warranties/*)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.warranty import (
    AdminRegistrationVerifyRequest,
    AdminWarrantyClaimUpdateRequest,
    ProductRegistrationResponse,
    WarrantyClaimResponse,
)
from app.services.warranty_service import (
    admin_list_registrations,
    admin_list_warranty_claims,
    admin_update_warranty_claim,
    admin_verify_registration,
    serialize_claim,
    serialize_registration,
)

router = APIRouter(prefix="/api/admin/warranties", tags=["Admin Warranties"])


@router.get("/registrations", response_model=list[ProductRegistrationResponse])
def admin_get_registrations(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    rows = admin_list_registrations(db)
    return [serialize_registration(r) for r in rows]


@router.patch("/registrations/{registration_id}", response_model=ProductRegistrationResponse)
def admin_verify_device_registration(
    registration_id: int,
    payload: AdminRegistrationVerifyRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    reg = admin_verify_registration(
        db,
        registration_id=registration_id,
        verification_status=payload.verification_status,
        admin_note=payload.admin_note,
    )
    return serialize_registration(reg)


@router.get("/claims", response_model=list[WarrantyClaimResponse])
def admin_get_claims(
    status_filter: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    rows = admin_list_warranty_claims(db, status_filter=status_filter)
    return [serialize_claim(c) for c in rows]


@router.patch("/claims/{claim_id}", response_model=WarrantyClaimResponse)
def admin_update_claim(
    claim_id: int,
    payload: AdminWarrantyClaimUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    claim = admin_update_warranty_claim(
        db,
        claim_id=claim_id,
        status_val=payload.status,
        admin_notes=payload.admin_notes,
    )
    return serialize_claim(claim)
