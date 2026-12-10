"""Pydantic schemas for Razorpay and COD payment lifecycle."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class RazorpayCreateOrderRequest(BaseModel):
    address_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=100)
    buy_now_product_id: int | None = Field(default=None, gt=0)
    buy_now_quantity: int = Field(default=1, ge=1, le=50)


class RazorpayVerifyRequest(BaseModel):
    order_id: int = Field(gt=0)
    razorpay_order_id: str = Field(min_length=4, max_length=100)
    razorpay_payment_id: str = Field(min_length=4, max_length=100)
    razorpay_signature: str = Field(min_length=10, max_length=255)


class RazorpayFailureRequest(BaseModel):
    order_id: int = Field(gt=0)
    razorpay_order_id: str = Field(min_length=4, max_length=100)
    reason: str = Field(default="Payment cancelled or failed", max_length=300)


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    gateway: str
    payment_method: str
    amount: Decimal
    currency: str
    status: str
    gateway_order_id: str | None
    gateway_payment_id: str | None
    failure_reason: str | None
    refund_id: str | None
    refund_status: str | None
    paid_at: datetime | None
    created_at: datetime
