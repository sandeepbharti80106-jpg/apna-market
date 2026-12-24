"""Public Knowledge Base FAQs and Newsletter Subscription APIs."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_customer_optional
from app.models.user import User
from app.schemas.brand import NewsletterSubscribeRequest, ProductFAQResponse
from app.services.knowledge_base_service import list_public_faqs
from app.services.launch_service import subscribe_newsletter

router = APIRouter(tags=["Knowledge Base & Newsletter"])


@router.get("/api/support/knowledge-base", response_model=list[ProductFAQResponse])
def public_knowledge_base(
    product_id: int | None = Query(default=None, gt=0),
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> list[dict]:
    faqs = list_public_faqs(db, product_id=product_id, q=q)
    return [
        {
            "id": f.id,
            "product_id": f.product_id,
            "product_name": f.product.name if f.product else None,
            "category_tag": f.category_tag,
            "question": f.question,
            "answer": f.answer,
            "display_order": f.display_order,
            "is_active": f.is_active,
        }
        for f in faqs
    ]


@router.post("/api/newsletter/subscribe", status_code=status.HTTP_201_CREATED)
def public_subscribe_newsletter(
    payload: NewsletterSubscribeRequest,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
) -> dict:
    sub, created = subscribe_newsletter(db, email=payload.email, user=customer)
    return {
        "message": (
            "Subscribed to NEXORA AI & Smart Gadget updates!"
            if created
            else "Your email is already subscribed to NEXORA updates."
        ),
        "email": sub.email,
        "subscribed": True,
    }
