"""Pydantic schemas for admin operations, inventory logs, and analytics."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class CustomerStatusUpdateRequest(BaseModel):
    is_active: bool


class InventoryTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    admin_id: int | None
    order_id: int | None
    change_type: str
    quantity_delta: int
    previous_stock: int
    new_stock: int
    note: str | None
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    total_products: int
    total_customers: int
    total_orders: int
    pending_orders: int
    product_revenue: Decimal = Decimal("0.00")
    total_shipping_charges: Decimal = Decimal("0.00")
    total_collected: Decimal = Decimal("0.00")
    total_revenue: Decimal
    low_stock_count: int
