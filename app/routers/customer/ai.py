"""AI Gadget Recommendation Assistant, Support Chatbot & Personalized Recs APIs (/api/ai/*)."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_customer_optional
from app.models.user import User
from app.schemas.ai import (
    AIChatRequest,
    AIChatResponse,
    AIRecommendRequest,
    AIRecommendResponse,
)
from app.schemas.product import ProductResponse
from app.services.ai_service import (
    get_personalized_recommendations,
    handle_ai_chatbot,
    recommend_products_assistant,
)
from app.utils.rate_limit import rate_limit

router = APIRouter(prefix="/api/ai", tags=["AI Assistant & Chatbot"])


@router.post("/recommend", response_model=AIRecommendResponse)
def ai_recommend_gadgets(
    payload: AIRecommendRequest,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    _: None = Depends(rate_limit("ai_recommend", max_requests=25, window_seconds=60)),
) -> dict:
    budget_dec = (
        Decimal(str(payload.max_budget)).quantize(Decimal("0.01"))
        if payload.max_budget is not None
        else None
    )
    return recommend_products_assistant(
        db,
        query=payload.query,
        user=customer,
        max_budget=budget_dec,
        category_id=payload.category_id,
        prefer_own_brand=payload.prefer_own_brand,
        in_stock_only=payload.in_stock_only,
    )


@router.post("/chat", response_model=AIChatResponse)
def ai_support_chatbot(
    payload: AIChatRequest,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    _: None = Depends(rate_limit("ai_chat", max_requests=30, window_seconds=60)),
) -> dict:
    return handle_ai_chatbot(
        db,
        message=payload.message,
        user=customer,
        product_id=payload.product_id,
        order_number=payload.order_number,
    )


@router.get("/recommendations/personalized", response_model=list[ProductResponse])
def ai_personalized_recommendations(
    limit: int = Query(default=8, ge=1, le=20),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    return get_personalized_recommendations(db, user=customer, limit=limit)
