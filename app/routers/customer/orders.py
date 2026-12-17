"""Customer order & payment REST API routes (/api/orders/* and /api/payments/*)."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.order import Order
from app.models.user import User
from app.schemas.order import (
    CheckoutRequest,
    CustomerOrderResponse,
    OrderCancelRequest,
    OrderResponse,
)
from app.schemas.payment import (
    PaymentResponse,
    RazorpayCreateOrderRequest,
    RazorpayFailureRequest,
    RazorpayVerifyRequest,
)
from app.services.order_service import (
    cancel_customer_order,
    complete_razorpay_payment,
    initiate_razorpay_checkout,
    mark_razorpay_payment_failed,
    place_cod_order,
)
from app.services.payment_service import verify_razorpay_webhook_signature
from app.services.settings_service import get_store_settings
from app.utils.security import decrypt_delivery_otp

orders_router = APIRouter(prefix="/api/orders", tags=["Orders"])
payments_router = APIRouter(prefix="/api/payments", tags=["Payments"])


def _to_customer_order(order: Order) -> CustomerOrderResponse:
    base = OrderResponse.model_validate(order).model_dump()
    otp = (
        decrypt_delivery_otp(order.delivery_otp_encrypted, order.id)
        if order.order_status not in ("delivered", "cancelled") and order.delivery_otp_encrypted
        else None
    )
    return CustomerOrderResponse(**base, delivery_otp=otp)


@orders_router.get("", response_model=list[CustomerOrderResponse])
def list_my_orders(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[CustomerOrderResponse]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.user_id == customer.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )
    return [_to_customer_order(order) for order in orders]


@orders_router.get("/{order_id}", response_model=CustomerOrderResponse)
def get_my_order(
    order_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CustomerOrderResponse:
    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order_id, Order.user_id == customer.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return _to_customer_order(order)


@orders_router.post("/checkout", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def checkout_cod_order(
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Order:
    if payload.payment_method != "cod":
        if not get_store_settings(db).online_payment_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Online payment is temporarily unavailable. Please choose Cash on Delivery.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /api/payments/razorpay/create-order for online payments.",
        )
    return place_cod_order(
        db,
        user=customer,
        address_id=payload.address_id,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        buy_now_product_id=payload.buy_now_product_id,
        buy_now_quantity=payload.buy_now_quantity,
    )


@orders_router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_my_order(
    order_id: int,
    payload: OrderCancelRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Order:
    return cancel_customer_order(
        db,
        user=customer,
        order_id=order_id,
        reason=payload.reason,
    )


@payments_router.post("/razorpay/create-order", status_code=status.HTTP_201_CREATED)
def razorpay_create_order(
    payload: RazorpayCreateOrderRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    return initiate_razorpay_checkout(
        db,
        user=customer,
        address_id=payload.address_id,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        buy_now_product_id=payload.buy_now_product_id,
        buy_now_quantity=payload.buy_now_quantity,
    )


@payments_router.post("/razorpay/verify", response_model=OrderResponse)
def razorpay_verify_payment(
    payload: RazorpayVerifyRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Order:
    return complete_razorpay_payment(
        db,
        user=customer,
        order_id=payload.order_id,
        razorpay_order_id=payload.razorpay_order_id,
        razorpay_payment_id=payload.razorpay_payment_id,
        razorpay_signature=payload.razorpay_signature,
    )


@payments_router.post("/razorpay/fail", response_model=OrderResponse)
def razorpay_mark_failed(
    payload: RazorpayFailureRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Order:
    return mark_razorpay_payment_failed(
        db,
        user=customer,
        order_id=payload.order_id,
        razorpay_order_id=payload.razorpay_order_id,
        reason=payload.reason,
    )


@payments_router.get("/orders/{order_id}", response_model=list[PaymentResponse])
def list_order_payments(
    order_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
):
    order = (
        db.query(Order)
        .options(joinedload(Order.payments))
        .filter(Order.id == order_id, Order.user_id == customer.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order.payments


@payments_router.post("/razorpay/webhook")
async def razorpay_webhook(request: Request) -> dict:
    raw = await request.body()
    sig = request.headers.get("x-razorpay-signature")
    if not verify_razorpay_webhook_signature(raw, sig):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook signature.",
        )
    return {"status": "accepted"}
