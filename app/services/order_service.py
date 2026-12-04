"""Order placement, stock deduction, Razorpay verification, and cancellation services."""

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import Product
from app.models.user import Address, User
from app.services.cart_service import build_cart_summary, clear_cart
from app.services.email_service import send_order_confirmation_email, send_order_status_email
from app.services.inventory_service import adjust_product_stock
from app.services.payment_service import (
    create_razorpay_gateway_order,
    sanitize_payment_payload,
    verify_razorpay_signature,
)
from app.utils.helpers import format_inr, generate_order_number


def _get_customer_address(db: Session, user_id: int, address_id: int) -> Address:
    address = (
        db.query(Address)
        .filter(
            Address.id == address_id,
            Address.user_id == user_id,
            Address.is_deleted.is_(False),
        )
        .first()
    )
    if not address:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Selected delivery address not found.",
        )
    return address


def _validate_cart_for_checkout(db: Session, user_id: int):
    summary = build_cart_summary(db, user_id)
    if not summary.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your shopping cart is empty.",
        )
    if summary.has_stock_issues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Some cart items exceed available stock or are unavailable.",
        )
    return summary


def _create_order_from_cart(
    db: Session,
    *,
    user: User,
    address: Address,
    payment_method: str,
    notes: str | None,
    idempotency_key: str | None,
    initial_order_status: str,
    initial_payment_status: str,
) -> Order:
    summary = _validate_cart_for_checkout(db, user.id)

    order = Order(
        order_number=generate_order_number(),
        user_id=user.id,
        address_id=address.id,
        shipping_full_name=address.full_name,
        shipping_mobile=address.mobile_number,
        shipping_address_line1=address.address_line1,
        shipping_address_line2=address.address_line2,
        shipping_landmark=address.landmark,
        shipping_city=address.city,
        shipping_state=address.state,
        shipping_pincode=address.pincode,
        payment_method=payment_method,
        order_status=initial_order_status,
        payment_status=initial_payment_status,
        subtotal_mrp=summary.subtotal_mrp,
        discount_amount=summary.discount_amount,
        subtotal=summary.subtotal,
        shipping_charge=summary.shipping_charge,
        total_amount=summary.final_amount,
        notes=notes,
        idempotency_key=idempotency_key,
    )
    db.add(order)
    db.flush()

    for ci in summary.items:
        product = db.query(Product).filter(Product.id == ci.product_id).first()
        if not product or product.is_deleted or not product.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product '{ci.product_name}' is no longer available.",
            )
        if product.stock_quantity < ci.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock for '{product.name}'.",
            )
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                product_sku=product.sku,
                product_image_url=product.primary_image_url,
                quantity=ci.quantity,
                original_unit_price=product.original_price,
                unit_price=product.discounted_price,
                line_total=(product.discounted_price * ci.quantity).quantize(Decimal("0.01")),
            )
        )
    db.flush()
    return order


def place_cod_order(
    db: Session,
    *,
    user: User,
    address_id: int,
    notes: str | None = None,
    idempotency_key: str | None = None,
) -> Order:
    """Place a Cash on Delivery order atomically, deducting stock and clearing cart."""
    if idempotency_key:
        existing = (
            db.query(Order)
            .options(joinedload(Order.items))
            .filter(Order.user_id == user.id, Order.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return existing

    address = _get_customer_address(db, user.id, address_id)
    order = _create_order_from_cart(
        db,
        user=user,
        address=address,
        payment_method="cod",
        notes=notes,
        idempotency_key=idempotency_key,
        initial_order_status="confirmed",
        initial_payment_status="cod_pending",
    )

    order_items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    for item in order_items:
        product = (
            db.query(Product)
            .filter(Product.id == item.product_id)
            .with_for_update()
            .first()
        )
        adjust_product_stock(
            db,
            product=product,
            quantity_delta=-item.quantity,
            change_type="order_deduction",
            note=f"Deducted for COD order {order.order_number}",
            order_id=order.id,
        )

    db.add(
        Payment(
            order_id=order.id,
            user_id=user.id,
            gateway="cod",
            payment_method="cod",
            amount=order.total_amount,
            currency="INR",
            status="pending",
        )
    )
    db.commit()
    clear_cart(db, user_id=user.id)

    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order.id)
        .first()
    )
    send_order_confirmation_email(
        user.email,
        user.full_name,
        order.order_number,
        format_inr(order.total_amount),
        "cod",
    )
    return order


def initiate_razorpay_checkout(
    db: Session,
    *,
    user: User,
    address_id: int,
    notes: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """Create pending order and backend Razorpay order (no stock deducted until verified)."""
    if idempotency_key:
        existing = (
            db.query(Order)
            .options(joinedload(Order.payments))
            .filter(Order.user_id == user.id, Order.idempotency_key == idempotency_key)
            .first()
        )
        if existing and existing.payments:
            p = existing.payments[-1]
            if p.gateway == "razorpay" and p.gateway_order_id and p.status in ("created", "pending"):
                return {
                    "order_id": existing.id,
                    "order_number": existing.order_number,
                    "razorpay_order_id": p.gateway_order_id,
                    "razorpay_key_id": settings.RAZORPAY_KEY_ID,
                    "amount_paise": int((existing.total_amount * Decimal("100")).to_integral_value()),
                    "currency": "INR",
                }

    address = _get_customer_address(db, user.id, address_id)
    order = _create_order_from_cart(
        db,
        user=user,
        address=address,
        payment_method="razorpay",
        notes=notes,
        idempotency_key=idempotency_key,
        initial_order_status="pending",
        initial_payment_status="pending",
    )

    amount_paise = int((order.total_amount * Decimal("100")).to_integral_value())
    rzp_order = create_razorpay_gateway_order(
        amount_paise=amount_paise,
        receipt=order.order_number,
        notes={"order_number": order.order_number, "user_id": str(user.id)},
    )
    rzp_order_id = rzp_order["id"]

    db.add(
        Payment(
            order_id=order.id,
            user_id=user.id,
            gateway="razorpay",
            payment_method="online",
            amount=order.total_amount,
            currency="INR",
            status="created",
            gateway_order_id=rzp_order_id,
            raw_payload=sanitize_payment_payload(rzp_order),
        )
    )
    db.commit()

    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "razorpay_order_id": rzp_order_id,
        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
        "amount_paise": amount_paise,
        "currency": "INR",
    }


def complete_razorpay_payment(
    db: Session,
    *,
    user: User,
    order_id: int,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> Order:
    """Verify Razorpay HMAC-SHA256 signature on backend, confirm order, and deduct stock."""
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    payment = (
        db.query(Payment)
        .filter(
            Payment.order_id == order.id,
            Payment.gateway == "razorpay",
            Payment.gateway_order_id == razorpay_order_id,
        )
        .first()
    )
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment order reference mismatch.",
        )

    # Idempotent replay guard to prevent duplicate stock deduction
    if payment.status == "captured" and order.payment_status == "paid":
        return order

    if not verify_razorpay_signature(
        razorpay_order_id=razorpay_order_id,
        razorpay_payment_id=razorpay_payment_id,
        razorpay_signature=razorpay_signature,
    ):
        payment.status = "failed"
        payment.failure_reason = "Invalid Razorpay payment signature"
        order.payment_status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Razorpay payment signature verification failed.",
        )

    # Ensure no duplicate payment ID processed elsewhere
    dup_pay = (
        db.query(Payment)
        .filter(
            Payment.gateway_payment_id == razorpay_payment_id,
            Payment.id != payment.id,
        )
        .first()
    )
    if dup_pay:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate payment transaction ID detected.",
        )

    for item in order.items:
        product = (
            db.query(Product)
            .filter(Product.id == item.product_id)
            .with_for_update()
            .first()
        )
        if not product or product.stock_quantity < item.quantity:
            payment.status = "failed"
            payment.failure_reason = f"Stock depleted before payment capture for {item.product_name}"
            order.payment_status = "failed"
            order.order_status = "cancelled"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock for '{item.product_name}'.",
            )
        adjust_product_stock(
            db,
            product=product,
            quantity_delta=-item.quantity,
            change_type="order_deduction",
            note=f"Deducted after verified Razorpay payment for {order.order_number}",
            order_id=order.id,
        )

    now = datetime.now(timezone.utc)
    payment.gateway_payment_id = razorpay_payment_id
    payment.gateway_signature = razorpay_signature
    payment.status = "captured"
    payment.paid_at = now
    order.payment_status = "paid"
    order.order_status = "confirmed"

    db.commit()
    clear_cart(db, user_id=user.id)
    db.refresh(order)

    send_order_confirmation_email(
        user.email,
        user.full_name,
        order.order_number,
        format_inr(order.total_amount),
        "razorpay",
    )
    return order


def mark_razorpay_payment_failed(
    db: Session,
    *,
    user: User,
    order_id: int,
    razorpay_order_id: str,
    reason: str,
) -> Order:
    """Record a failed or cancelled Razorpay checkout without altering inventory."""
    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    payment = (
        db.query(Payment)
        .filter(
            Payment.order_id == order.id,
            Payment.gateway == "razorpay",
            Payment.gateway_order_id == razorpay_order_id,
        )
        .first()
    )
    if payment and payment.status != "captured":
        payment.status = "failed"
        payment.failure_reason = reason[:300]
        if order.order_status == "pending":
            order.payment_status = "failed"
            order.order_status = "cancelled"
            order.cancelled_reason = reason[:300]
            order.cancelled_at = datetime.now(timezone.utc)
        db.commit()
    db.refresh(order)
    return order


def cancel_customer_order(
    db: Session, *, user: User, order_id: int, reason: str
) -> Order:
    """Allow customer to cancel eligible orders and restore inventory atomically."""
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.order_status not in {"pending", "confirmed", "processing"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order cannot be cancelled once status is '{order.order_status}'.",
        )

    previous_status = order.order_status
    was_stock_deducted = order.payment_method == "cod" or order.payment_status == "paid"
    if was_stock_deducted and previous_status != "cancelled":
        for item in order.items:
            product = (
                db.query(Product)
                .filter(Product.id == item.product_id)
                .with_for_update()
                .first()
            )
            if product:
                adjust_product_stock(
                    db,
                    product=product,
                    quantity_delta=item.quantity,
                    change_type="order_cancellation_restore",
                    note=f"Restored on customer cancellation of {order.order_number}",
                    order_id=order.id,
                )

    now = datetime.now(timezone.utc)
    order.order_status = "cancelled"
    order.cancelled_reason = reason
    order.cancelled_at = now

    for payment in order.payments:
        if payment.status == "captured":
            payment.status = "refunded"
            payment.refund_status = "initiated"
            order.payment_status = "refunded"
        elif payment.status in ("created", "pending"):
            payment.status = "cancelled"
            order.payment_status = "cancelled"

    db.commit()
    db.refresh(order)
    send_order_status_email(user.email, user.full_name, order.order_number, "cancelled")
    return order
