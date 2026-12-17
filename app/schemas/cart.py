"""Pydantic schemas for shopping cart operations."""

from decimal import Decimal

from pydantic import BaseModel, Field


class CartAddRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=50)


class CartUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemResponse(BaseModel):
    id: int
    product_id: int
    product_name: str
    product_slug: str
    image_url: str
    original_price: Decimal
    discounted_price: Decimal
    discount_percentage: int
    quantity: int
    stock_quantity: int
    is_available: bool
    line_mrp_total: Decimal
    line_total: Decimal
    line_savings: Decimal


class CartSummaryResponse(BaseModel):
    items: list[CartItemResponse]
    total_items: int
    subtotal_mrp: Decimal
    discount_amount: Decimal
    subtotal: Decimal
    shipping_charge: Decimal
    free_shipping_threshold: Decimal
    minimum_order_amount: Decimal = Decimal("100.00")
    remaining_for_minimum_order: Decimal = Decimal("0.00")
    meets_minimum_order: bool = False
    minimum_order_message: str | None = None
    final_amount: Decimal
    has_stock_issues: bool
