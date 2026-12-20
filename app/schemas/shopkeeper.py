"""Pydantic schemas for Shopkeeper authentication, shops, products, orders, and reports."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.schemas.user import _normalize_mobile


class ShopkeeperRegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    mobile_number: str = Field(min_length=10, max_length=20)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)
    business_name: str = Field(min_length=2, max_length=150)
    preferred_category_id: int | None = Field(default=None, gt=0)
    business_phone: str | None = Field(default=None, max_length=20)
    business_address: str | None = Field(default=None, max_length=500)
    business_description: str | None = Field(default=None, max_length=2000)

    @field_validator("full_name", "business_name")
    @classmethod
    def clean_names(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Must be at least 2 characters.")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return _normalize_mobile(v)

    @field_validator("business_phone")
    @classmethod
    def validate_business_phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return _normalize_mobile(v)

    @model_validator(mode="after")
    def validate_passwords(self) -> "ShopkeeperRegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        if not any(c.isalpha() for c in self.password) or not any(
            c.isdigit() for c in self.password
        ):
            raise ValueError("Password must include at least one letter and one digit.")
        return self


class ShopkeeperLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ShopkeeperApprovalActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=400)


class ShopkeeperOrderStatusUpdateRequest(BaseModel):
    order_status: str = Field(
        pattern=r"^(pending|confirmed|processing|shipped|delivered|cancelled)$"
    )
    reason: str | None = Field(default=None, max_length=300)
    delivery_otp: str | None = Field(default=None, pattern=r"^\d{6}$")


class ShopkeeperQuickPriceStockRequest(BaseModel):
    original_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    discounted_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    stock_quantity: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    return_policy: str | None = Field(default=None, pattern=r"^(returnable|non_returnable)$")

    @model_validator(mode="after")
    def check_prices(self) -> "ShopkeeperQuickPriceStockRequest":
        if (
            self.original_price is not None
            and self.discounted_price is not None
            and self.discounted_price > self.original_price
        ):
            raise ValueError("Discounted price cannot exceed original price.")
        return self


class ShopkeeperResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    full_name: str
    email: EmailStr
    mobile_number: str
    is_email_verified: bool
    is_active: bool
    last_login_at: datetime | None = None
    approval_status: str
    approval_note: str | None = None
    business_name: str
    business_phone: str
    business_address: str | None = None
    business_description: str | None = None
    preferred_category_id: int | None = None
    preferred_category_name: str | None = None
    commission_rate: Decimal = Decimal("0.00")
    shop_count: int = 0
    product_count: int = 0
    orders_count: int = 0
    total_sales: Decimal = Decimal("0.00")
    created_at: datetime
