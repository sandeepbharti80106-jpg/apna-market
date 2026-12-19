"""Admin customer management API (/api/admin/customers/*)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.order import Order
from app.models.user import AdminUser, User
from app.schemas.admin import CustomerStatusUpdateRequest
from app.schemas.order import OrderResponse
from app.schemas.user import CustomerResponse
from app.services.session_service import revoke_all_user_sessions

router = APIRouter(prefix="/api/admin/customers", tags=["Admin Customers"])


@router.get("", response_model=list[CustomerResponse])
def admin_list_customers(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[User]:
    query = db.query(User).filter(User.role == "customer", User.is_deleted.is_(False))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(term),
                User.email.ilike(term),
                User.mobile_number.ilike(term),
            )
        )
    return query.order_by(User.created_at.desc()).all()


@router.get("/{customer_id}")
def admin_customer_detail(
    customer_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    user = (
        db.query(User)
        .filter(User.id == customer_id, User.role == "customer", User.is_deleted.is_(False))
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return {
        "customer": CustomerResponse.model_validate(user).model_dump(mode="json"),
        "orders": [OrderResponse.model_validate(o).model_dump(mode="json") for o in orders],
    }


@router.patch("/{customer_id}/status", response_model=CustomerResponse)
def admin_toggle_customer_status(
    customer_id: int,
    payload: CustomerStatusUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> User:
    user = (
        db.query(User)
        .filter(User.id == customer_id, User.role == "customer", User.is_deleted.is_(False))
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found.")
    user.is_active = payload.is_active
    if not payload.is_active:
        revoke_all_user_sessions(db, user_id=user.id, reason="account_deactivated")
    db.commit()
    db.refresh(user)
    return user
