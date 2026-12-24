"""Pydantic schemas for AI Innovation Lab Launches and Customer Notify Me registrations."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ProductLaunchCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    tagline: str | None = Field(default=None, max_length=300)
    concept_description: str | None = Field(default=None, max_length=5000)
    ai_highlights: str | None = Field(default=None, max_length=3000)
    category_id: int | None = Field(default=None, gt=0)
    brand_id: int | None = Field(default=None, gt=0)
    prototype_image_url: str | None = Field(default=None, max_length=500)
    launch_status: str = Field(
        default="coming_soon",
        pattern=r"^(concept|prototype|coming_soon|launched)$",
    )
    expected_launch_date: date | None = None
    estimated_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    is_own_innovation: bool = True
    linked_product_id: int | None = Field(default=None, gt=0)
    is_active: bool = True


class ProductLaunchUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, max_length=220)
    tagline: str | None = Field(default=None, max_length=300)
    concept_description: str | None = Field(default=None, max_length=5000)
    ai_highlights: str | None = Field(default=None, max_length=3000)
    category_id: int | None = Field(default=None, gt=0)
    brand_id: int | None = Field(default=None, gt=0)
    prototype_image_url: str | None = Field(default=None, max_length=500)
    launch_status: str | None = Field(
        default=None,
        pattern=r"^(concept|prototype|coming_soon|launched)$",
    )
    expected_launch_date: date | None = None
    estimated_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    is_own_innovation: bool | None = None
    linked_product_id: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class LaunchNotifyRequest(BaseModel):
    email: EmailStr
    name: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=400)


class ProductLaunchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    tagline: str | None = None
    concept_description: str | None = None
    ai_highlights: str | None = None
    category_id: int | None = None
    brand_id: int | None = None
    brand_name: str | None = None
    prototype_image_url: str | None = None
    display_image_url: str = ""
    launch_status: str
    expected_launch_date: date | None = None
    estimated_price: Decimal | None = None
    is_own_innovation: bool = True
    linked_product_id: int | None = None
    is_active: bool = True
    interest_count: int = 0
    created_at: datetime
    updated_at: datetime
