"""Genuine Customer Reviews and Testimonials service tied to verified delivered purchases."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.ai_catalog import ProductReview
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User


def serialize_review(rev: ProductReview) -> dict:
    return {
        "id": rev.id,
        "product_id": rev.product_id,
        "user_id": rev.user_id,
        "reviewer_name": rev.user.full_name if rev.user else "Verified Customer",
        "rating": rev.rating,
        "title": rev.title,
        "comment": rev.comment,
        "is_verified_purchase": bool(rev.is_verified_purchase),
        "is_approved": bool(rev.is_approved),
        "created_at": rev.created_at,
    }


def list_product_reviews(db: Session, product_id: int) -> list[ProductReview]:
    return (
        db.query(ProductReview)
        .options(joinedload(ProductReview.user))
        .filter(ProductReview.product_id == product_id, ProductReview.is_approved.is_(True))
        .order_by(ProductReview.created_at.desc(), ProductReview.id.desc())
        .all()
    )


def get_recent_homepage_testimonials(db: Session, *, limit: int = 6) -> list[ProductReview]:
    """Return real customer reviews from database (empty if no genuine reviews exist yet)."""
    return (
        db.query(ProductReview)
        .options(joinedload(ProductReview.user), joinedload(ProductReview.product))
        .filter(ProductReview.is_approved.is_(True), ProductReview.rating >= 4)
        .order_by(ProductReview.is_verified_purchase.desc(), ProductReview.created_at.desc())
        .limit(limit)
        .all()
    )


def create_or_update_review(
    db: Session,
    *,
    customer: User,
    product_id: int,
    rating: int,
    title: str | None,
    comment: str,
) -> ProductReview:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_deleted.is_(False), Product.is_active.is_(True))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    verified_order_item = (
        db.query(OrderItem.id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            Order.user_id == customer.id,
            Order.order_status == "delivered",
            OrderItem.product_id == product.id,
        )
        .first()
    )
    is_verified = verified_order_item is not None

    existing = (
        db.query(ProductReview)
        .filter(ProductReview.product_id == product.id, ProductReview.user_id == customer.id)
        .first()
    )
    if existing:
        existing.rating = rating
        existing.title = title.strip() if title and title.strip() else None
        existing.comment = comment.strip()
        existing.is_verified_purchase = existing.is_verified_purchase or is_verified
        db.commit()
        return (
            db.query(ProductReview)
            .options(joinedload(ProductReview.user))
            .filter(ProductReview.id == existing.id)
            .first()
        )  # type: ignore[return-value]

    review = ProductReview(
        product_id=product.id,
        user_id=customer.id,
        rating=rating,
        title=title.strip() if title and title.strip() else None,
        comment=comment.strip(),
        is_verified_purchase=is_verified,
        is_approved=True,
    )
    db.add(review)
    db.commit()
    return (
        db.query(ProductReview)
        .options(joinedload(ProductReview.user))
        .filter(ProductReview.id == review.id)
        .first()
    )  # type: ignore[return-value]
