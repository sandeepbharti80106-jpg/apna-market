"""Admin Shopkeeper Application & Vendor Account Management API (/api/admin/shopkeepers/*)."""

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.shopkeeper import ShopkeeperApprovalActionRequest, ShopkeeperResponse
from app.services.shopkeeper_service import admin_list_shopkeepers, admin_review_shopkeeper

router = APIRouter(prefix="/api/admin/shopkeepers", tags=["Admin Shopkeepers"])


@router.get("", response_model=list[ShopkeeperResponse])
def list_admin_shopkeepers(
    q: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
):
    return admin_list_shopkeepers(db, q=q, approval_status=approval_status)


@router.patch("/{shopkeeper_id}/approve", response_model=ShopkeeperResponse)
def approve_shopkeeper(
    shopkeeper_id: int,
    payload: ShopkeeperApprovalActionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    return admin_review_shopkeeper(
        db,
        shopkeeper_id=shopkeeper_id,
        admin=admin,
        action="approve",
        reason=payload.reason if payload else None,
    )


@router.patch("/{shopkeeper_id}/reject", response_model=ShopkeeperResponse)
def reject_shopkeeper(
    shopkeeper_id: int,
    payload: ShopkeeperApprovalActionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    return admin_review_shopkeeper(
        db,
        shopkeeper_id=shopkeeper_id,
        admin=admin,
        action="reject",
        reason=payload.reason if payload else None,
    )


@router.patch("/{shopkeeper_id}/suspend", response_model=ShopkeeperResponse)
def suspend_shopkeeper(
    shopkeeper_id: int,
    payload: ShopkeeperApprovalActionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    return admin_review_shopkeeper(
        db,
        shopkeeper_id=shopkeeper_id,
        admin=admin,
        action="suspend",
        reason=payload.reason if payload else None,
    )


@router.patch("/{shopkeeper_id}/reactivate", response_model=ShopkeeperResponse)
def reactivate_shopkeeper(
    shopkeeper_id: int,
    payload: ShopkeeperApprovalActionRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    return admin_review_shopkeeper(
        db,
        shopkeeper_id=shopkeeper_id,
        admin=admin,
        action="reactivate",
        reason=payload.reason if payload else None,
    )
