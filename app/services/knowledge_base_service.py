"""Product Knowledge Base, Setup Guides, Manuals, and FAQ service."""

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.ai_catalog import ProductFAQ
from app.models.product import Product


def list_public_faqs(
    db: Session,
    *,
    product_id: int | None = None,
    q: str | None = None,
) -> list[ProductFAQ]:
    query = (
        db.query(ProductFAQ)
        .options(joinedload(ProductFAQ.product))
        .filter(ProductFAQ.is_active.is_(True))
    )
    if product_id is not None:
        query = query.filter(ProductFAQ.product_id == product_id)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(ProductFAQ.question.ilike(term), ProductFAQ.answer.ilike(term)))
    return query.order_by(ProductFAQ.display_order.asc(), ProductFAQ.id.desc()).all()


def admin_list_faqs(db: Session) -> list[ProductFAQ]:
    return (
        db.query(ProductFAQ)
        .options(joinedload(ProductFAQ.product))
        .order_by(ProductFAQ.display_order.asc(), ProductFAQ.id.desc())
        .all()
    )


def admin_create_faq(db: Session, data: dict) -> ProductFAQ:
    pid = data.get("product_id")
    if pid is not None:
        prod = db.query(Product).filter(Product.id == pid, Product.is_deleted.is_(False)).first()
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    faq = ProductFAQ(
        product_id=pid,
        category_tag=str(data.get("category_tag") or "setup").strip(),
        question=str(data["question"]).strip(),
        answer=str(data["answer"]).strip(),
        display_order=int(data.get("display_order", 0)),
        is_active=bool(data.get("is_active", True)),
    )
    db.add(faq)
    db.commit()
    return (
        db.query(ProductFAQ)
        .options(joinedload(ProductFAQ.product))
        .filter(ProductFAQ.id == faq.id)
        .first()
    )  # type: ignore[return-value]


def admin_update_faq(db: Session, faq_id: int, updates: dict) -> ProductFAQ:
    faq = db.query(ProductFAQ).filter(ProductFAQ.id == faq_id).first()
    if not faq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ entry not found.")
    for k, v in updates.items():
        setattr(faq, k, v)
    db.commit()
    return (
        db.query(ProductFAQ)
        .options(joinedload(ProductFAQ.product))
        .filter(ProductFAQ.id == faq.id)
        .first()
    )  # type: ignore[return-value]


def admin_delete_faq(db: Session, faq_id: int) -> None:
    faq = db.query(ProductFAQ).filter(ProductFAQ.id == faq_id).first()
    if not faq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ entry not found.")
    db.delete(faq)
    db.commit()
