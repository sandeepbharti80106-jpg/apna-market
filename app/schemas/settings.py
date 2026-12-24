"""Pydantic schemas for persistent Admin Store Settings, Dynamic Shipping Tiers, and Sales Reset."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _validate_shipping_tiers_consistency(
    *,
    minimum_order_amount: Decimal,
    t1_min: Decimal,
    t1_max: Decimal,
    t2_min: Decimal,
    t2_max: Decimal,
    t3_min: Decimal,
    t3_max: Decimal,
    t4_min: Decimal,
) -> None:
    """Ensure shipping tiers are continuous, non-overlapping, logically ordered, and match minimum order."""
    if t1_min != minimum_order_amount:
        raise ValueError(
            "Minimum order amount must match the first shipping tier minimum amount."
        )
    if t1_max <= t1_min:
        raise ValueError("First shipping tier maximum must be greater than its minimum.")

    if t2_min < t1_max:
        raise ValueError("Shipping tiers cannot overlap: Tier 2 minimum must not be less than Tier 1 maximum.")
    if t2_min > t1_max:
        raise ValueError("Shipping tiers must be continuous: Tier 2 minimum must equal Tier 1 maximum.")
    if t2_max <= t2_min:
        raise ValueError("Second shipping tier maximum must be greater than its minimum.")

    if t3_min < t2_max:
        raise ValueError("Shipping tiers cannot overlap: Tier 3 minimum must not be less than Tier 2 maximum.")
    if t3_min > t2_max:
        raise ValueError("Shipping tiers must be continuous: Tier 3 minimum must equal Tier 2 maximum.")
    if t3_max <= t3_min:
        raise ValueError("Third shipping tier maximum must be greater than its minimum.")

    if t4_min < t3_max:
        raise ValueError("Shipping tiers cannot overlap: Final tier minimum must not be less than Tier 3 maximum.")
    if t4_min > t3_max:
        raise ValueError("Shipping tiers must be continuous: Final tier minimum must equal Tier 3 maximum.")


class AdminShippingSettingsRequest(BaseModel):
    """Validated configuration payload for minimum order threshold and all 4 shipping tiers."""

    minimum_order_amount: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier1_min: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier1_max: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier1_charge: Decimal = Field(ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier2_min: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier2_max: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier2_charge: Decimal = Field(ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier3_min: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier3_max: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier3_charge: Decimal = Field(ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier4_min: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier4_charge: Decimal = Field(ge=Decimal("0.00"), le=Decimal("50000.00"))

    @model_validator(mode="after")
    def validate_tier_ranges(self) -> "AdminShippingSettingsRequest":
        _validate_shipping_tiers_consistency(
            minimum_order_amount=self.minimum_order_amount.quantize(Decimal("0.01")),
            t1_min=self.shipping_tier1_min.quantize(Decimal("0.01")),
            t1_max=self.shipping_tier1_max.quantize(Decimal("0.01")),
            t2_min=self.shipping_tier2_min.quantize(Decimal("0.01")),
            t2_max=self.shipping_tier2_max.quantize(Decimal("0.01")),
            t3_min=self.shipping_tier3_min.quantize(Decimal("0.01")),
            t3_max=self.shipping_tier3_max.quantize(Decimal("0.01")),
            t4_min=self.shipping_tier4_min.quantize(Decimal("0.01")),
        )
        return self


class AdminStoreSettingsUpdateRequest(BaseModel):
    """Partial or full update payload for store order, shipping, and payment settings."""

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
    shopkeeper_orders_enabled: bool | None = Field(
        default=None,
        description="Toggle whether approved shopkeepers can access and manage Shop Orders.",
    )
    return_window_days: int | None = Field(
        default=None,
        ge=0,
        le=365,
        description="Number of days after delivery during which returnable products can be returned.",
    )
    ai_assistant_enabled: bool | None = None
    ai_chatbot_enabled: bool | None = None
    ai_daily_limit_per_user: int | None = Field(default=None, ge=1, le=5000)
    shipping_tier1_min: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier1_max: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier1_charge: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier2_min: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier2_max: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier2_charge: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier3_min: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier3_max: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier3_charge: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("50000.00"))
    shipping_tier4_min: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100000.00"))
    shipping_tier4_charge: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("50000.00"))

    @model_validator(mode="after")
    def validate_payload(self) -> "AdminStoreSettingsUpdateRequest":
        tier_fields = (
            self.shipping_tier1_min,
            self.shipping_tier1_max,
            self.shipping_tier1_charge,
            self.shipping_tier2_min,
            self.shipping_tier2_max,
            self.shipping_tier2_charge,
            self.shipping_tier3_min,
            self.shipping_tier3_max,
            self.shipping_tier3_charge,
            self.shipping_tier4_min,
            self.shipping_tier4_charge,
        )
        has_any_tier = any(v is not None for v in tier_fields)
        if (
            self.minimum_order_amount is None
            and self.online_payment_enabled is None
            and self.shopkeeper_orders_enabled is None
            and self.return_window_days is None
            and self.ai_assistant_enabled is None
            and self.ai_chatbot_enabled is None
            and self.ai_daily_limit_per_user is None
            and not has_any_tier
        ):
            raise ValueError("Provide at least one setting to update.")

        if has_any_tier:
            if any(v is None for v in tier_fields) or self.minimum_order_amount is None:
                raise ValueError("All shipping tier boundaries, charges, and minimum order amount are required together.")
            _validate_shipping_tiers_consistency(
                minimum_order_amount=self.minimum_order_amount.quantize(Decimal("0.01")),
                t1_min=self.shipping_tier1_min.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t1_max=self.shipping_tier1_max.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t2_min=self.shipping_tier2_min.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t2_max=self.shipping_tier2_max.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t3_min=self.shipping_tier3_min.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t3_max=self.shipping_tier3_max.quantize(Decimal("0.01")),  # type: ignore[union-attr]
                t4_min=self.shipping_tier4_min.quantize(Decimal("0.01")),  # type: ignore[union-attr]
            )
        return self


class AdminStoreSettingsResponse(BaseModel):
    """Serialized store settings response returned to Admin Console (no secret exposure)."""

    model_config = ConfigDict(from_attributes=True)

    id: int = 1
    minimum_order_amount: Decimal
    shipping_tier1_min: Decimal
    shipping_tier1_max: Decimal
    shipping_tier1_charge: Decimal
    shipping_tier2_min: Decimal
    shipping_tier2_max: Decimal
    shipping_tier2_charge: Decimal
    shipping_tier3_min: Decimal
    shipping_tier3_max: Decimal
    shipping_tier3_charge: Decimal
    shipping_tier4_min: Decimal
    shipping_tier4_charge: Decimal
    online_payment_enabled: bool
    shopkeeper_orders_enabled: bool = True
    return_window_days: int = 7
    ai_assistant_enabled: bool = True
    ai_chatbot_enabled: bool = True
    ai_daily_limit_per_user: int = 50
    ai_configured: bool = False
    ai_provider: str = ""
    razorpay_configured: bool
    razorpay_warning: str | None = None
    updated_at: datetime | None = None


class SalesResetRequest(BaseModel):
    """Strict confirmation payload required before resetting sales history."""

    confirmation_phrase: str = Field(min_length=1, max_length=50)


class SalesResetResponse(BaseModel):
    """Verified sales reset outcome including backup details and cleared row counts."""

    message: str
    backup_file: str
    backup_sha256: str
    orders_cleared: int
    order_items_cleared: int
    payments_cleared: int
    redirect_url: str = "/admin/dashboard"
