"""Pydantic schemas for dynamic Storefront Shops."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ShopBase(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str | None = Field(default=None, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    category_id: int = Field(gt=0)
    is_active: bool = True


class ShopCreate(ShopBase):
    pass


class ShopUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    slug: str | None = Field(default=None, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    category_id: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


class ShopResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shopkeeper_id: int | None = None
    owner_name: str | None = None
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    display_logo_url: str
    contact_email: str | None = None
    contact_phone: str | None = None
    address: str | None = None
    category_id: int
    category_name: str | None = None
    approval_status: str = "approved"
    product_count: int = 0
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ShopListResponse(BaseModel):
    items: list[ShopResponse]
    total: int
    page: int
    page_size: int
