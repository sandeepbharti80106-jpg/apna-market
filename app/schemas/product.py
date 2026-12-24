"""Pydantic schemas for products, images, and stock adjustments."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


from app.schemas.brand import ProductSpecificationPayload, ProductSpecificationResponse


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
    brand_id: int | None = Field(default=None, gt=0)
    product_origin: str = Field(default="third_party", pattern=r"^(own_brand|third_party)$")
    product_type: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    sku: str | None = Field(default=None, max_length=64)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    ai_capabilities: str | None = Field(default=None, max_length=4000)
    use_cases: str | None = Field(default=None, max_length=3000)
    compatibility: str | None = Field(default=None, max_length=500)
    connectivity: str | None = Field(default=None, max_length=300)
    battery_details: str | None = Field(default=None, max_length=300)
    warranty_months: int = Field(default=12, ge=0, le=120)
    shipping_details: str | None = Field(default=None, max_length=300)
    video_url: str | None = Field(default=None, max_length=500)
    manual_url: str | None = Field(default=None, max_length=500)
    setup_guide: str | None = Field(default=None, max_length=5000)
    original_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    discounted_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    stock_quantity: int = Field(default=0, ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)
    is_active: bool = True
    is_featured: bool = False
    is_best_seller: bool = False
    is_new_arrival: bool = False
    return_policy: str = Field(
        default="non_returnable",
        pattern=r"^(returnable|non_returnable)$",
    )
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=500)
    specifications: list[ProductSpecificationPayload] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_prices(self) -> "ProductCreate":
        if self.discounted_price > self.original_price:
            raise ValueError("Discounted price cannot exceed original price.")
        return self


class ProductUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    shop_id: int | None = Field(default=None, gt=0)
    brand_id: int | None = Field(default=None, gt=0)
    product_origin: str | None = Field(default=None, pattern=r"^(own_brand|third_party)$")
    product_type: str | None = Field(default=None, max_length=80)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    sku: str | None = Field(default=None, max_length=64)
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    ai_capabilities: str | None = Field(default=None, max_length=4000)
    use_cases: str | None = Field(default=None, max_length=3000)
    compatibility: str | None = Field(default=None, max_length=500)
    connectivity: str | None = Field(default=None, max_length=300)
    battery_details: str | None = Field(default=None, max_length=300)
    warranty_months: int | None = Field(default=None, ge=0, le=120)
    shipping_details: str | None = Field(default=None, max_length=300)
    video_url: str | None = Field(default=None, max_length=500)
    manual_url: str | None = Field(default=None, max_length=500)
    setup_guide: str | None = Field(default=None, max_length=5000)
    original_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    discounted_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    stock_quantity: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    is_featured: bool | None = None
    is_best_seller: bool | None = None
    is_new_arrival: bool | None = None
    return_policy: str | None = Field(
        default=None,
        pattern=r"^(returnable|non_returnable)$",
    )
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=500)
    specifications: list[ProductSpecificationPayload] | None = None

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
    brand_id: int | None = None
    display_brand_name: str = ""
    product_origin: str = "third_party"
    is_own_brand: bool = False
    product_type: str | None = None
    name: str
    slug: str
    sku: str
    short_description: str | None
    description: str | None
    ai_capabilities: str | None = None
    use_cases: str | None = None
    compatibility: str | None = None
    connectivity: str | None = None
    battery_details: str | None = None
    warranty_months: int = 12
    shipping_details: str | None = None
    video_url: str | None = None
    manual_url: str | None = None
    setup_guide: str | None = None
    original_price: Decimal
    discounted_price: Decimal
    discount_percentage: int
    stock_quantity: int
    low_stock_threshold: int
    is_active: bool
    is_featured: bool
    is_best_seller: bool = False
    is_new_arrival: bool = False
    return_policy: str = "non_returnable"
    seo_title: str | None = None
    seo_description: str | None = None
    is_in_stock: bool
    is_low_stock: bool
    average_rating: float = 0.0
    review_count: int = 0
    primary_image_url: str
    images: list[ProductImageResponse] = []
    specifications: list[ProductSpecificationResponse] = []
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
