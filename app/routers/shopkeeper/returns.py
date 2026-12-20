"""Shopkeeper My Returns scoped API routes (/api/shopkeeper/returns/*). No refund authority."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.returns import (
    ReturnPickupScheduleRequest,
    ReturnReceiveRequest,
    ReturnRequestResponse,
    ReturnShopkeeperNoteRequest,
)
from app.services.return_service import (
    list_shopkeeper_returns,
    serialize_return_request,
    shopkeeper_add_return_note,
    shopkeeper_prepare_pickup,
    shopkeeper_receive_return_item,
)

router = APIRouter(prefix="/api/shopkeeper/returns", tags=["Shopkeeper Returns"])


@router.get("", response_model=list[ReturnRequestResponse])
def shopkeeper_list_my_returns(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> list[dict]:
    rows = list_shopkeeper_returns(db, shopkeeper, status_filter=status_filter)
    return [serialize_return_request(r, include_refund_bank_details=False) for r in rows]


@router.post("/{return_id}/note", response_model=ReturnRequestResponse)
def shopkeeper_note_return(
    return_id: int,
    payload: ReturnShopkeeperNoteRequest,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    updated = shopkeeper_add_return_note(
        db,
        shopkeeper=shopkeeper,
        return_id=return_id,
        note=payload.note,
    )
    return serialize_return_request(updated, include_refund_bank_details=False)


@router.post("/{return_id}/prepare-pickup", response_model=ReturnRequestResponse)
def shopkeeper_prepare_return_pickup(
    return_id: int,
    payload: ReturnPickupScheduleRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    updated = shopkeeper_prepare_pickup(
        db,
        shopkeeper=shopkeeper,
        return_id=return_id,
        pickup_scheduled_at=payload.pickup_scheduled_at if payload else None,
        pickup_partner_note=payload.pickup_partner_note if payload else None,
    )
    return serialize_return_request(updated, include_refund_bank_details=False)


@router.post("/{return_id}/receive", response_model=ReturnRequestResponse)
def shopkeeper_receive_return(
    return_id: int,
    payload: ReturnReceiveRequest,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    updated = shopkeeper_receive_return_item(
        db,
        shopkeeper=shopkeeper,
        return_id=return_id,
        item_condition=payload.item_condition,
        note=payload.note,
    )
    return serialize_return_request(updated, include_refund_bank_details=False)


@router.post("/{return_id}/approve")
@router.post("/{return_id}/reject")
@router.post("/{return_id}/refund")
def shopkeeper_forbidden_refund_actions(
    return_id: int,
    _shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Shopkeepers cannot approve, reject, or initiate refunds. Administrator approval is required.",
    )
