"""Pydantic schemas for product Return Requests, Status History, and Refunds."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ReturnCreateRequest(BaseModel):
    order_id: int = Field(gt=0)
    order_item_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)
    reason: str = Field(
        pattern=r"^(damaged_product|wrong_product|defective_product|missing_items|not_as_described|other)$"
    )
    description: str | None = Field(default=None, max_length=2000)


class ReturnDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    rejection_reason: str | None = Field(default=None, max_length=500)


class ReturnPickupScheduleRequest(BaseModel):
    pickup_scheduled_at: datetime | None = None
    pickup_partner_note: str | None = Field(default=None, max_length=255)


class ReturnReceiveRequest(BaseModel):
    item_condition: str = Field(pattern=r"^(restockable|damaged)$")
    note: str | None = Field(default=None, max_length=500)


class ReturnShopkeeperNoteRequest(BaseModel):
    note: str = Field(min_length=2, max_length=1000)


class ReturnRefundInitiateRequest(BaseModel):
    refund_method: str | None = Field(
        default=None,
        pattern=r"^(razorpay|cod_cash|cod_upi|cod_bank)$",
    )
    refund_reference: str | None = Field(default=None, max_length=150)
    refund_upi_or_bank_details: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, max_length=120)
    mark_completed: bool = True


class ReturnHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    actor_role: str
    actor_id: int | None = None
    actor_name: str
    note: str | None = None
    created_at: datetime


class ReturnRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    return_number: str
    order_id: int
    order_number: str = ""
    payment_method: str = ""
    order_item_id: int
    user_id: int
    customer_name: str = ""
    customer_email: str = ""
    product_id: int
    product_name: str = ""
    product_image_url: str | None = None
    shop_id: int | None = None
    shop_name: str | None = None
    quantity: int
    reason: str
    description: str | None = None
    evidence_images: list[str] = []
    status: str
    rejection_reason: str | None = None
    admin_notes: str | None = None
    shopkeeper_notes: str | None = None
    pickup_scheduled_at: datetime | None = None
    pickup_partner_note: str | None = None
    received_at: datetime | None = None
    item_condition: str | None = None
    restocked: bool = False
    restocked_at: datetime | None = None
    restocked_by_role: str | None = None
    refund_amount: Decimal
    refund_method: str | None = None
    refund_status: str
    refund_reference: str | None = None
    refund_upi_or_bank_details: str | None = None
    refund_failure_reason: str | None = None
    refund_initiated_at: datetime | None = None
    refund_completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    histories: list[ReturnHistoryResponse] = []
