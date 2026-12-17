"""Pydantic schemas for persistent Admin Store Settings."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AdminStoreSettingsUpdateRequest(BaseModel):
    """Partial or full update payload for store order and payment settings."""

    minimum_order_amount: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        le=Decimal("100000.00"),
        description="Minimum eligible order subtotal in INR.",
    )
    online_payment_enabled: bool | None = Field(
        default=None,
        description="Toggle Razorpay online payment visibility and enforcement.",
    )

    @model_validator(mode="after")
    def validate_at_least_one_field(self) -> "AdminStoreSettingsUpdateRequest":
        if self.minimum_order_amount is None and self.online_payment_enabled is None:
            raise ValueError("Provide at least one setting to update.")
        return self


class AdminStoreSettingsResponse(BaseModel):
    """Serialized store settings response returned to Admin Console (no secret exposure)."""

    model_config = ConfigDict(from_attributes=True)

    id: int = 1
    minimum_order_amount: Decimal
    online_payment_enabled: bool
    razorpay_configured: bool
    razorpay_warning: str | None = None
    updated_at: datetime | None = None
