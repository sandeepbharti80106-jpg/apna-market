"""Pydantic schemas for Brands, Specifications, FAQs, Reviews, and Newsletter."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class BrandCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=3000)
    logo_url: str | None = Field(default=None, max_length=500)
    website_url: str | None = Field(default=None, max_length=500)
    is_own_brand: bool = False
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Brand name must be at least 2 characters.")
        return cleaned


class BrandUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=3000)
    logo_url: str | None = Field(default=None, max_length=500)
    website_url: str | None = Field(default=None, max_length=500)
    is_own_brand: bool | None = None
    is_active: bool | None = None


class BrandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str | None = None
    logo_url: str | None = None
    display_logo_url: str = ""
    website_url: str | None = None
    is_own_brand: bool = False
    is_active: bool = True
    product_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProductSpecificationPayload(BaseModel):
    spec_group: str | None = Field(default=None, max_length=80)
    spec_key: str = Field(min_length=1, max_length=120)
    spec_value: str = Field(min_length=1, max_length=400)
    display_order: int = Field(default=0, ge=0, le=9999)


class ProductSpecificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    spec_group: str | None = None
    spec_key: str
    spec_value: str
    display_order: int


class ProductFAQCreateRequest(BaseModel):
    product_id: int | None = Field(default=None, gt=0)
    category_tag: str = Field(default="setup", min_length=2, max_length=60)
    question: str = Field(min_length=5, max_length=300)
    answer: str = Field(min_length=5, max_length=4000)
    display_order: int = Field(default=0, ge=0, le=9999)
    is_active: bool = True


class ProductFAQUpdateRequest(BaseModel):
    product_id: int | None = Field(default=None, gt=0)
    category_tag: str | None = Field(default=None, min_length=2, max_length=60)
    question: str | None = Field(default=None, min_length=5, max_length=300)
    answer: str | None = Field(default=None, min_length=5, max_length=4000)
    display_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None


class ProductFAQResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int | None = None
    product_name: str | None = None
    category_tag: str
    question: str
    answer: str
    display_order: int
    is_active: bool


class ProductReviewCreateRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    title: str | None = Field(default=None, max_length=160)
    comment: str = Field(min_length=5, max_length=2000)


class ProductReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    user_id: int
    reviewer_name: str = ""
    rating: int
    title: str | None = None
    comment: str
    is_verified_purchase: bool = False
    is_approved: bool = True
    created_at: datetime


class NewsletterSubscribeRequest(BaseModel):
    email: EmailStr
