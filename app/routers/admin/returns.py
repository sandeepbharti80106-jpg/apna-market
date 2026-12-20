"""Admin Returns & Refunds management REST API routes (/api/admin/returns/*)."""

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.returns import (
    ReturnDecisionRequest,
    ReturnPickupScheduleRequest,
    ReturnReceiveRequest,
    ReturnRefundInitiateRequest,
    ReturnRequestResponse,
)
from app.services.return_service import (
    admin_approve_return,
    admin_close_return,
    admin_initiate_refund,
    admin_mark_refund_completed,
    admin_receive_return_item,
    admin_reject_return,
    admin_schedule_pickup,
    get_return_request_full,
    list_admin_returns,
    serialize_return_request,
)

router = APIRouter(prefix="/api/admin/returns", tags=["Admin Returns"])


@router.get("", response_model=list[ReturnRequestResponse])
def admin_list_return_requests(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    rows = list_admin_returns(db, q=q, status_filter=status_filter)
    return [serialize_return_request(r) for r in rows]


@router.post("/{return_id}/approve", response_model=ReturnRequestResponse)
def admin_approve_return_request(
    return_id: int,
    payload: ReturnDecisionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    updated = admin_approve_return(
        db,
        admin=admin,
        return_id=return_id,
        note=payload.note if payload else None,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/reject", response_model=ReturnRequestResponse)
def admin_reject_return_request(
    return_id: int,
    payload: ReturnDecisionRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    updated = admin_reject_return(
        db,
        admin=admin,
        return_id=return_id,
        rejection_reason=payload.rejection_reason,
        note=payload.note,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/schedule-pickup", response_model=ReturnRequestResponse)
def admin_schedule_return_pickup(
    return_id: int,
    payload: ReturnPickupScheduleRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    updated = admin_schedule_pickup(
        db,
        admin=admin,
        return_id=return_id,
        pickup_scheduled_at=payload.pickup_scheduled_at if payload else None,
        pickup_partner_note=payload.pickup_partner_note if payload else None,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/receive", response_model=ReturnRequestResponse)
def admin_receive_returned_item(
    return_id: int,
    payload: ReturnReceiveRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    updated = admin_receive_return_item(
        db,
        admin=admin,
        return_id=return_id,
        item_condition=payload.item_condition,
        note=payload.note,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/refund", response_model=ReturnRequestResponse)
def admin_initiate_return_refund(
    return_id: int,
    payload: ReturnRefundInitiateRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    body = payload or ReturnRefundInitiateRequest()
    updated = admin_initiate_refund(
        db,
        admin=admin,
        return_id=return_id,
        refund_method=body.refund_method,
        refund_reference=body.refund_reference,
        refund_upi_or_bank_details=body.refund_upi_or_bank_details,
        note=body.note,
        idempotency_key=body.idempotency_key,
        mark_completed=body.mark_completed,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/refund/complete", response_model=ReturnRequestResponse)
def admin_complete_return_refund(
    return_id: int,
    payload: ReturnRefundInitiateRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    body = payload or ReturnRefundInitiateRequest()
    updated = admin_mark_refund_completed(
        db,
        admin=admin,
        return_id=return_id,
        refund_reference=body.refund_reference,
        note=body.note,
    )
    return serialize_return_request(updated)


@router.post("/{return_id}/close", response_model=ReturnRequestResponse)
def admin_close_return_request(
    return_id: int,
    payload: ReturnDecisionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    updated = admin_close_return(
        db,
        admin=admin,
        return_id=return_id,
        note=payload.note if payload else None,
    )
    return serialize_return_request(updated)
