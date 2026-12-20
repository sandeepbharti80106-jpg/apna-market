"""Order placement, stock deduction, Razorpay verification, and cancellation services."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import Address, User
from app.services.cart_service import (
    build_buy_now_summary,
    build_cart_summary,
    clear_cart,
    format_minimum_order_message,
)
from app.services.settings_service import get_store_settings
from app.services.email_service import (
    send_delivery_otp_email,
    send_order_confirmation_email,
    send_order_status_email,
)
from app.services.inventory_service import adjust_product_stock
from app.services.payment_service import (
    create_razorpay_gateway_order,
    sanitize_payment_payload,
    verify_razorpay_signature,
)
from app.utils.helpers import format_inr, generate_order_number
from app.utils.security import (
    encrypt_delivery_otp,
    generate_numeric_otp,
    hash_otp,
    verify_otp_hash,
)
from app.utils.sms import dispatch_sms, mask_mobile_number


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


def _validate_items_for_checkout(
    db: Session,
    user_id: int,
    *,
    buy_now_product_id: int | None = None,
    buy_now_quantity: int = 1,
):
    if buy_now_product_id is not None:
        summary = build_buy_now_summary(
            db, product_id=buy_now_product_id, quantity=buy_now_quantity
        )
    else:
        summary = build_cart_summary(db, user_id)
    if not summary.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your shopping cart is empty.",
        )
    if summary.has_stock_issues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Some items exceed available stock or are unavailable.",
        )
    if summary.subtotal < summary.minimum_order_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=format_minimum_order_message(summary.minimum_order_amount),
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
    buy_now_product_id: int | None = None,
    buy_now_quantity: int = 1,
) -> Order:
    summary = _validate_items_for_checkout(
        db,
        user.id,
        buy_now_product_id=buy_now_product_id,
        buy_now_quantity=buy_now_quantity,
    )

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
        product = (
            db.query(Product)
            .options(
                joinedload(Product.shop).joinedload(Shop.category),
                joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
            )
            .filter(Product.id == ci.product_id)
            .first()
        )
        inactive_shop = bool(
            product
            and product.shop_id is not None
            and (not product.shop or not product.shop.is_storefront_visible)
        )
        if not product or product.is_deleted or not product.is_active or inactive_shop:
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
                shop_id=product.shop_id,
                shop_name=product.shop.name if product.shop else None,
                product_name=product.name,
                product_sku=product.sku,
                product_image_url=product.primary_image_url,
                quantity=ci.quantity,
                original_unit_price=product.original_price,
                unit_price=product.discounted_price,
                line_total=(product.discounted_price * ci.quantity).quantize(Decimal("0.01")),
                item_status=initial_order_status,
                return_policy_snapshot=product.return_policy,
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
    buy_now_product_id: int | None = None,
    buy_now_quantity: int = 1,
) -> Order:
    """Place a Cash on Delivery order atomically, deducting stock and clearing cart when applicable."""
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
        buy_now_product_id=buy_now_product_id,
        buy_now_quantity=buy_now_quantity,
    )

    order_items = sorted(
        db.query(OrderItem).filter(OrderItem.order_id == order.id).all(),
        key=lambda it: it.product_id or 0,
    )
    for item in order_items:
        product = (
            db.query(Product)
            .filter(Product.id == item.product_id)
            .execution_options(populate_existing=True)
            .with_for_update()
            .first()
        )
        if not product:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product '{item.product_name}' is no longer available.",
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
    if buy_now_product_id is None:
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
    buy_now_product_id: int | None = None,
    buy_now_quantity: int = 1,
) -> dict:
    """Create pending order and backend Razorpay order (no stock deducted until verified)."""
    store_settings = get_store_settings(db)
    if not store_settings.online_payment_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Online payment is temporarily unavailable. Please choose Cash on Delivery.",
        )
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
        buy_now_product_id=buy_now_product_id,
        buy_now_quantity=buy_now_quantity,
    )

    amount_paise = int((order.total_amount * Decimal("100")).to_integral_value())
    rzp_order = create_razorpay_gateway_order(
        amount_paise=amount_paise,
        receipt=order.order_number,
        notes={"order_number": order.order_number, "user_id": str(user.id)},
    )
    rzp_order_id = rzp_order["id"]
    payload_meta = dict(rzp_order)
    payload_meta["checkout_mode"] = "buy_now" if buy_now_product_id is not None else "cart"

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
            raw_payload=sanitize_payment_payload(payload_meta),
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
    locked_order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not locked_order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .execution_options(populate_existing=True)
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

    if order.order_status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order has already been cancelled.",
        )

    for item in sorted(order.items, key=lambda it: it.product_id or 0):
        product = (
            db.query(Product)
            .filter(Product.id == item.product_id)
            .execution_options(populate_existing=True)
            .with_for_update()
            .first()
        )
        failed_reason: str | None = None
        if not product:
            failed_reason = f"Product unavailable before payment capture for {item.product_name}"
        else:
            try:
                adjust_product_stock(
                    db,
                    product=product,
                    quantity_delta=-item.quantity,
                    change_type="order_deduction",
                    note=f"Deducted after verified Razorpay payment for {order.order_number}",
                    order_id=order.id,
                )
            except HTTPException:
                failed_reason = f"Stock depleted before payment capture for {item.product_name}"

        if failed_reason is not None:
            db.rollback()
            failed_order = (
                db.query(Order)
                .filter(Order.id == order_id, Order.user_id == user.id)
                .first()
            )
            failed_payment = (
                db.query(Payment)
                .filter(
                    Payment.order_id == order_id,
                    Payment.gateway == "razorpay",
                    Payment.gateway_order_id == razorpay_order_id,
                )
                .first()
            )
            if failed_payment and failed_order:
                failed_payment.status = "failed"
                failed_payment.failure_reason = failed_reason
                failed_order.payment_status = "failed"
                failed_order.order_status = "cancelled"
                db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock for '{item.product_name}'.",
            )

    now = datetime.now(timezone.utc)
    payment.gateway_payment_id = razorpay_payment_id
    payment.gateway_signature = razorpay_signature
    payment.status = "captured"
    payment.paid_at = now
    order.payment_status = "paid"
    order.order_status = "confirmed"
    for item in order.items:
        if item.item_status != "cancelled":
            item.item_status = "confirmed"

    db.commit()
    checkout_mode = "cart"
    if payment.raw_payload:
        try:
            checkout_mode = json.loads(payment.raw_payload).get("checkout_mode", "cart")
        except Exception:
            checkout_mode = "cart"
    if checkout_mode != "buy_now":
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
    locked_order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not locked_order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.payments))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .execution_options(populate_existing=True)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.order_status not in {"pending", "confirmed"}:
        if order.order_status in {"processing", "shipped"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This order can no longer be cancelled because it has entered processing or a later stage.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Order cannot be cancelled once status is '{order.order_status}'.",
        )

    previous_status = order.order_status
    was_stock_deducted = order.payment_method == "cod" or order.payment_status == "paid"
    if was_stock_deducted and previous_status != "cancelled":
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
                    note=f"Restored on customer cancellation of {order.order_number}",
                    order_id=order.id,
                )
            item.item_status = "cancelled"
    else:
        for item in order.items:
            item.item_status = "cancelled"

    now = datetime.now(timezone.utc)
    order.order_status = "cancelled"
    order.cancelled_reason = reason
    order.cancelled_at = now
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

    db.commit()
    db.refresh(order)
    send_order_status_email(user.email, user.full_name, order.order_number, "cancelled")
    return order


def issue_delivery_otp(db: Session, order: Order) -> str:
    """Generate a 6-digit delivery confirmation OTP and dispatch via mobile SMS & email."""
    if order.order_status in {"delivered", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot send delivery OTP for a {order.order_status} order.",
        )

    otp = generate_numeric_otp(6)
    now = datetime.now(timezone.utc)
    subject_key = f"order:{order.id}:{order.shipping_mobile}"

    order.delivery_otp_hash = hash_otp(subject_key, "delivery_confirmation", otp)
    order.delivery_otp_encrypted = encrypt_delivery_otp(otp, order.id)
    order.delivery_otp_sent_at = now
    order.delivery_otp_expires_at = now + timedelta(hours=settings.DELIVERY_OTP_EXPIRE_HOURS)
    order.delivery_otp_attempts = 0
    order.delivery_otp_verified_at = None

    sms_text = (
        f"Apna Market: Your delivery confirmation OTP for order {order.order_number} is {otp}. "
        "Share this OTP with our delivery partner only after receiving your package."
    )
    dispatch_sms(order.shipping_mobile, sms_text)

    if order.user:
        send_delivery_otp_email(
            order.user.email,
            order.user.full_name,
            order.order_number,
            mask_mobile_number(order.shipping_mobile),
            otp,
        )
    return otp


def verify_delivery_otp_for_order(db: Session, order: Order, submitted_otp: str) -> None:
    """Verify submitted 6-digit delivery confirmation OTP in constant time."""
    if not order.delivery_otp_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delivery OTP has not been sent yet. Mark order as Shipped or click Send Delivery OTP first.",
        )

    now = datetime.now(timezone.utc)
    expires_at = order.delivery_otp_expires_at
    if expires_at is not None:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Delivery OTP has expired. Please send a fresh OTP to customer mobile.",
            )

    if order.delivery_otp_attempts >= 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum delivery OTP attempts exceeded. Please resend a new OTP.",
        )

    subject_key = f"order:{order.id}:{order.shipping_mobile}"
    if not verify_otp_hash(subject_key, "delivery_confirmation", submitted_otp, order.delivery_otp_hash):
        order.delivery_otp_attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid delivery confirmation OTP.",
        )

    order.delivery_otp_hash = None
    order.delivery_otp_encrypted = None
    order.delivery_otp_verified_at = now


def sync_parent_order_status_from_items(db: Session, order: Order) -> str:
    """Recompute master Order.order_status from its OrderItem fulfillment statuses."""
    items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    if not items:
        return order.order_status
    rank = {
        "pending": 0,
        "confirmed": 1,
        "processing": 2,
        "shipped": 3,
        "delivered": 4,
    }
    active_items = [it for it in items if it.item_status != "cancelled"]
    if not active_items:
        order.order_status = "cancelled"
        return "cancelled"
    min_item = min(active_items, key=lambda it: rank.get(it.item_status, 0))
    order.order_status = min_item.item_status
    return order.order_status
