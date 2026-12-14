"""Pydantic schemas for promotional banners."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BannerCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    subtitle: str | None = Field(default=None, max_length=300)
    badge_text: str | None = Field(default=None, max_length=80)
    image_url: str = Field(min_length=1, max_length=500)
    link_url: str | None = Field(default="/#shop-by-category", max_length=500)
    display_order: int = Field(default=0, ge=0, le=9999)
    is_active: bool = True


class BannerUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    subtitle: str | None = Field(default=None, max_length=300)
    badge_text: str | None = Field(default=None, max_length=80)
    image_url: str | None = Field(default=None, min_length=1, max_length=500)
    link_url: str | None = Field(default=None, max_length=500)
    display_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None


class BannerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    subtitle: str | None
    badge_text: str | None
    image_url: str
    link_url: str | None
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
