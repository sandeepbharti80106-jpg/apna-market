"""Admin order management API (/api/admin/orders/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.order import Order
from app.models.product import Product
from app.models.user import AdminUser
from app.schemas.order import OrderResponse, OrderStatusUpdateRequest
from app.services.email_service import send_order_status_email
from app.services.inventory_service import adjust_product_stock
from app.services.order_service import issue_delivery_otp, verify_delivery_otp_for_order

router = APIRouter(prefix="/api/admin/orders", tags=["Admin Orders"])


@router.get("", response_model=list[OrderResponse])
def admin_list_orders(
    order_status: str | None = Query(default=None),
    payment_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[Order]:
    query = db.query(Order).options(joinedload(Order.items), joinedload(Order.payments))
    if order_status:
        query = query.filter(Order.order_status == order_status)
    if payment_status:
        query = query.filter(Order.payment_status == payment_status)
    return query.order_by(Order.created_at.desc(), Order.id.desc()).all()


@router.get("/{order_id}")
def admin_order_detail(
    order_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments), joinedload(Order.user))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return {
        "order": OrderResponse.model_validate(order).model_dump(mode="json"),
        "customer": {
            "id": order.user.id,
            "full_name": order.user.full_name,
            "email": order.user.email,
            "mobile_number": order.user.mobile_number,
        }
        if order.user
        else None,
        "payments": [
            {
                "id": p.id,
                "gateway": p.gateway,
                "status": p.status,
                "amount": str(p.amount),
                "gateway_order_id": p.gateway_order_id,
                "gateway_payment_id": p.gateway_payment_id,
                "refund_status": p.refund_status,
            }
            for p in order.payments
        ],
    }


@router.post("/{order_id}/send-delivery-otp")
def admin_send_delivery_otp(
    order_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Generate and send a 6-digit delivery confirmation OTP to the customer's mobile."""
    order = (
        db.query(Order)
        .options(joinedload(Order.user))
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    issue_delivery_otp(db, order)
    db.commit()
    db.refresh(order)
    return {
        "message": f"Delivery OTP sent to {order.masked_shipping_mobile}.",
        "masked_mobile": order.masked_shipping_mobile,
        "sent_at": order.delivery_otp_sent_at.isoformat() if order.delivery_otp_sent_at else None,
    }


@router.patch("/{order_id}/status", response_model=OrderResponse)
def admin_update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> Order:
    locked_order = (
        db.query(Order)
        .filter(Order.id == order_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not locked_order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments), joinedload(Order.user))
        .filter(Order.id == order_id)
        .execution_options(populate_existing=True)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.order_status == "cancelled" and payload.order_status != "cancelled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancelled orders cannot be reopened.",
        )

    previous_status = order.order_status
    new_status = payload.order_status
    now = datetime.now(timezone.utc)

    if new_status == "cancelled" and previous_status != "cancelled":
        if previous_status == "delivered":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Delivered orders cannot be cancelled.",
            )
        was_stock_deducted = order.payment_method == "cod" or order.payment_status == "paid"
        if was_stock_deducted:
            for item in sorted(order.items, key=lambda it: it.product_id or 0):
                if item.item_status == "cancelled":
                    continue
                product = (
                    db.query(Product)
                    .filter(Product.id == item.product_id)
                    .execution_options(populate_existing=True)
                    .with_for_update()
                    .first()
                )
                if product:
                    adjust_product_stock(
                        db,
                        product=product,
                        quantity_delta=item.quantity,
                        change_type="order_cancellation_restore",
                        note=f"Restored after admin cancelled order {order.order_number}",
                        admin_id=admin.id,
                        order_id=order.id,
                    )
        order.cancelled_at = now
        order.cancelled_reason = payload.reason or "Cancelled by administrator"
        order.delivery_otp_hash = None
        order.delivery_otp_encrypted = None
        for payment in order.payments:
            if payment.status == "captured":
                payment.status = "refunded"
                payment.refund_status = "initiated"
                order.payment_status = "refunded"
            elif payment.status in ("created", "pending"):
                payment.status = "cancelled"
                order.payment_status = "cancelled"
        for item in order.items:
            item.item_status = "cancelled"

    elif new_status == "shipped" and previous_status != "shipped":
        if previous_status == "delivered":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Delivered orders cannot revert to shipped.",
            )
        if not order.delivery_otp_hash:
            issue_delivery_otp(db, order)

    elif new_status == "delivered" and previous_status != "delivered":
        if settings.REQUIRE_DELIVERY_OTP:
            if not payload.delivery_otp:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Customer mobile Delivery OTP is required to mark order as delivered.",
                )
            verify_delivery_otp_for_order(db, order, payload.delivery_otp)
        order.delivered_at = now
        if order.payment_method == "cod":
            order.payment_status = "paid"
            for payment in order.payments:
                if payment.gateway == "cod":
                    payment.status = "captured"
                    payment.paid_at = now

    order.order_status = new_status
    if new_status != "cancelled":
        for item in order.items:
            if item.item_status != "cancelled":
                item.item_status = new_status
    db.commit()
    db.refresh(order)

    if order.user:
        send_order_status_email(
            order.user.email, order.user.full_name, order.order_number, new_status
        )
    return order
