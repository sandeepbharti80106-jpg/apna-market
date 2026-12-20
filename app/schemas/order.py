"""Pydantic schemas for checkout and order management."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CheckoutRequest(BaseModel):
    address_id: int = Field(gt=0)
    payment_method: str = Field(pattern=r"^(cod|razorpay)$")
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=100)
    buy_now_product_id: int | None = Field(default=None, gt=0)
    buy_now_quantity: int = Field(default=1, ge=1, le=50)


class OrderCancelRequest(BaseModel):
    reason: str = Field(default="Cancelled by customer", min_length=3, max_length=300)


class OrderStatusUpdateRequest(BaseModel):
    order_status: str = Field(
        pattern=r"^(pending|confirmed|processing|shipped|delivered|cancelled)$"
    )
    reason: str | None = Field(default=None, max_length=300)
    delivery_otp: str | None = Field(default=None, pattern=r"^\d{6}$")


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    shop_id: int | None = None
    shop_name: str | None = None
    product_name: str
    product_sku: str
    product_image_url: str | None
    quantity: int
    original_unit_price: Decimal
    unit_price: Decimal
    line_total: Decimal
    return_policy_snapshot: str = "non_returnable"


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    user_id: int
    shipping_full_name: str
    shipping_mobile: str
    shipping_address_line1: str
    shipping_address_line2: str | None
    shipping_landmark: str | None
    shipping_city: str
    shipping_state: str
    shipping_pincode: str
    payment_method: str
    order_status: str
    payment_status: str
    subtotal_mrp: Decimal
    discount_amount: Decimal
    subtotal: Decimal
    shipping_charge: Decimal
    total_amount: Decimal
    notes: str | None
    cancelled_reason: str | None
    cancelled_at: datetime | None
    delivered_at: datetime | None
    delivery_otp_sent_at: datetime | None = None
    delivery_otp_verified_at: datetime | None = None
    delivery_otp_sent: bool = False
    masked_shipping_mobile: str = ""
    created_at: datetime
    items: list[OrderItemResponse] = []


class CustomerOrderResponse(OrderResponse):
    """Customer-scoped order payload exposing active delivery confirmation OTP only to owner."""

    delivery_otp: str | None = None
