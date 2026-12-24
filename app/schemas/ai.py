"""Pydantic schemas for AI Gadget Recommendation Assistant and Support Chatbot."""

from pydantic import BaseModel, Field


class AIRecommendRequest(BaseModel):
    query: str = Field(min_length=2, max_length=600)
    max_budget: float | None = Field(default=None, gt=0)
    category_id: int | None = Field(default=None, gt=0)
    prefer_own_brand: bool = False
    in_stock_only: bool = True


class AIChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=800)
    product_id: int | None = Field(default=None, gt=0)
    order_number: str | None = Field(default=None, max_length=40)


class RecommendedProductItem(BaseModel):
    id: int
    name: str
    slug: str
    brand_name: str
    product_origin: str
    category_name: str
    price: str
    original_price: str
    discount_percentage: int
    in_stock: bool
    stock_quantity: int
    warranty_months: int
    ai_capabilities: str | None = None
    connectivity: str | None = None
    primary_image_url: str
    url: str
    reason: str


class AIRecommendResponse(BaseModel):
    query: str
    used_llm: bool = False
    summary: str
    recommendations: list[RecommendedProductItem] = []
    compare_url: str | None = None


class AIChatResponse(BaseModel):
    used_llm: bool = False
    reply: str
    related_products: list[RecommendedProductItem] = []
    escalate_support_url: str = "/support"
    requires_login_for_order: bool = False
