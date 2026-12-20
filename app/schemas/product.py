"""Pydantic schemas for products, images, and stock adjustments."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ProductImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    image_url: str
    alt_text: str | None
    is_primary: bool
    display_order: int


class ProductCreate(BaseModel):
    category_id: int = Field(gt=0)
    shop_id: int | None = Field(default=None, gt=0)
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    sku: str | None = Field(default=None, max_length=64)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    original_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    discounted_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    stock_quantity: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)
    is_active: bool = True
    is_featured: bool = False
    return_policy: str = Field(
        default="non_returnable",
        pattern=r"^(returnable|non_returnable)$",
    )

    @model_validator(mode="after")
    def check_prices(self) -> "ProductCreate":
        if self.discounted_price > self.original_price:
            raise ValueError("Discounted price cannot exceed original price.")
        return self


class ProductUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    shop_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    sku: str | None = Field(default=None, max_length=64)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    original_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    discounted_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    stock_quantity: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    is_featured: bool | None = None
    return_policy: str | None = Field(
        default=None,
        pattern=r"^(returnable|non_returnable)$",
    )

    @model_validator(mode="after")
    def check_prices(self) -> "ProductUpdate":
        if (
            self.original_price is not None
            and self.discounted_price is not None
            and self.discounted_price > self.original_price
        ):
            raise ValueError("Discounted price cannot exceed original price.")
        return self


class StockAdjustRequest(BaseModel):
    quantity_delta: int
    note: str | None = Field(default="Manual admin stock adjustment", max_length=255)

    @field_validator("quantity_delta")
    @classmethod
    def check_nonzero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Stock adjustment quantity_delta must be non-zero.")
        return value


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    shop_id: int | None = None
    shop_name: str | None = None
    name: str
    slug: str
    sku: str
    short_description: str | None
    description: str | None
    original_price: Decimal
    discounted_price: Decimal
    discount_percentage: int
    stock_quantity: int
    low_stock_threshold: int
    is_active: bool
    is_featured: bool
    return_policy: str = "non_returnable"
    is_in_stock: bool
    is_low_stock: bool
    primary_image_url: str
    images: list[ProductImageResponse] = []
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
