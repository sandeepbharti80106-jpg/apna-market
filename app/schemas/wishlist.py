"""Pydantic schemas for customer wishlist operations."""

from decimal import Decimal

from pydantic import BaseModel, Field


class WishlistAddRequest(BaseModel):
    product_id: int = Field(gt=0)


class WishlistItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_slug: str
    image_url: str
    original_price: Decimal
    discounted_price: Decimal
    discount_percentage: int
    stock_quantity: int
    is_in_stock: bool


class WishlistResponse(BaseModel):
    items: list[WishlistItemResponse]
    total_items: int
