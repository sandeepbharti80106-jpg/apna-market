"""Pydantic schemas for Customer Support tickets and conversation messages."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SupportTicketCreateRequest(BaseModel):
    category: str = Field(
        pattern=r"^(order_issue|payment_refund|delivery_otp|product_quality|account_other)$"
    )
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=3000)
    order_id: int | None = Field(default=None, gt=0)
    product_id: int | None = Field(default=None, gt=0)

    @field_validator("subject", "description")
    @classmethod
    def clean_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class SupportReplyRequest(BaseModel):
    message: str = Field(min_length=2, max_length=3000)

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Reply message must be at least 2 characters.")
        return cleaned


class AdminSupportUpdateRequest(BaseModel):
    status: str | None = Field(
        default=None,
        pattern=r"^(open|in_progress|resolved|closed)$",
    )
    reply_message: str | None = Field(default=None, min_length=2, max_length=3000)


class SupportMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    sender_role: str
    sender_name: str
    message: str
    created_at: datetime


class SupportTicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    user_id: int
    order_id: int | None = None
    order_number: str | None = None
    product_id: int | None = None
    product_name: str | None = None
    category: str
    subject: str
    description: str
    status: str
    last_reply_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[SupportMessageResponse] = []
