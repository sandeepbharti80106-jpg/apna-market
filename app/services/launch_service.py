"""AI Innovation Lab launch management, Notify Me registrations, and newsletter subscriptions."""

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.ai_catalog import (
    LAUNCH_STATUSES,
    LaunchInterest,
    NewsletterSubscription,
    ProductLaunch,
)
from app.models.user import User
from app.utils.helpers import slugify


def _unique_launch_slug(db: Session, base_slug: str, exclude_id: int | None = None) -> str:
    candidate = base_slug
    counter = 1
    while True:
        q = db.query(ProductLaunch).filter(ProductLaunch.slug == candidate)
        if exclude_id is not None:
            q = q.filter(ProductLaunch.id != exclude_id)
        if not q.first():
            return candidate
        counter += 1
        candidate = f"{base_slug}-{counter}"


def _launch_interest_counts(db: Session, launch_ids: list[int]) -> dict[int, int]:
    if not launch_ids:
        return {}
    rows = (
        db.query(LaunchInterest.launch_id, func.count(LaunchInterest.id))
        .filter(LaunchInterest.launch_id.in_(launch_ids))
        .group_by(LaunchInterest.launch_id)
        .all()
    )
    return {int(lid): int(cnt) for lid, cnt in rows}


def serialize_launch(launch: ProductLaunch, *, interest_count: int = 0) -> dict:
    return {
        "id": launch.id,
        "name": launch.name,
        "slug": launch.slug,
        "tagline": launch.tagline,
        "concept_description": launch.concept_description,
        "ai_highlights": launch.ai_highlights,
        "category_id": launch.category_id,
        "brand_id": launch.brand_id,
        "brand_name": launch.brand.name if launch.brand and not launch.brand.is_deleted else ("Apna Market Lab" if launch.is_own_innovation else None),
        "prototype_image_url": launch.prototype_image_url,
        "display_image_url": launch.display_image_url,
        "launch_status": launch.launch_status,
        "expected_launch_date": launch.expected_launch_date,
        "estimated_price": launch.estimated_price,
        "is_own_innovation": bool(launch.is_own_innovation),
        "linked_product_id": launch.linked_product_id,
        "is_active": bool(launch.is_active),
        "interest_count": int(interest_count),
        "created_at": launch.created_at,
        "updated_at": launch.updated_at,
    }


def list_public_launches(
    db: Session, *, own_only: bool | None = None, limit: int = 24
) -> tuple[list[ProductLaunch], dict[int, int]]:
    q = (
        db.query(ProductLaunch)
        .options(joinedload(ProductLaunch.brand), joinedload(ProductLaunch.category))
        .filter(ProductLaunch.is_active.is_(True))
    )
    if own_only is True:
        q = q.filter(ProductLaunch.is_own_innovation.is_(True))
    elif own_only is False:
        q = q.filter(ProductLaunch.is_own_innovation.is_(False))
    launches = q.order_by(ProductLaunch.id.desc()).limit(limit).all()
    counts = _launch_interest_counts(db, [item.id for item in launches])
    return launches, counts


def list_admin_launches(db: Session) -> tuple[list[ProductLaunch], dict[int, int]]:
    launches = (
        db.query(ProductLaunch)
        .options(
            joinedload(ProductLaunch.brand),
            joinedload(ProductLaunch.category),
            joinedload(ProductLaunch.interests),
        )
        .order_by(ProductLaunch.id.desc())
        .all()
    )
    counts = _launch_interest_counts(db, [item.id for item in launches])
    return launches, counts


def admin_create_launch(db: Session, data: dict) -> ProductLaunch:
    clean_name = " ".join(str(data["name"]).strip().split())
    slug = _unique_launch_slug(db, slugify(data.get("slug") or clean_name))
    status_val = str(data.get("launch_status") or "coming_soon")
    if status_val not in LAUNCH_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid launch status.",
        )
    launch = ProductLaunch(
        name=clean_name,
        slug=slug,
        tagline=data.get("tagline"),
        concept_description=data.get("concept_description"),
        ai_highlights=data.get("ai_highlights"),
        category_id=data.get("category_id"),
        brand_id=data.get("brand_id"),
        prototype_image_url=data.get("prototype_image_url"),
        launch_status=status_val,
        expected_launch_date=data.get("expected_launch_date"),
        estimated_price=data.get("estimated_price"),
        is_own_innovation=bool(data.get("is_own_innovation", True)),
        linked_product_id=data.get("linked_product_id"),
        is_active=bool(data.get("is_active", True)),
    )
    db.add(launch)
    db.commit()
    db.refresh(launch)
    return launch


def admin_update_launch(db: Session, launch_id: int, updates: dict) -> ProductLaunch:
    launch = db.query(ProductLaunch).filter(ProductLaunch.id == launch_id).first()
    if not launch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Launch item not found.")

    if "name" in updates and updates["name"]:
        updates["name"] = " ".join(updates["name"].strip().split())
    if "slug" in updates and updates["slug"]:
        updates["slug"] = _unique_launch_slug(db, slugify(updates["slug"]), exclude_id=launch.id)
    for k, v in updates.items():
        setattr(launch, k, v)
    db.commit()
    db.refresh(launch)
    return launch


def admin_delete_launch(db: Session, launch_id: int) -> None:
    launch = db.query(ProductLaunch).filter(ProductLaunch.id == launch_id).first()
    if not launch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Launch item not found.")
    db.delete(launch)
    db.commit()


def register_launch_interest(
    db: Session,
    *,
    launch_id: int,
    email: str,
    name: str | None = None,
    notes: str | None = None,
    user: User | None = None,
) -> tuple[LaunchInterest, bool]:
    """Idempotently register a Notify Me alert for an upcoming Innovation Lab gadget."""
    launch = (
        db.query(ProductLaunch)
        .filter(ProductLaunch.id == launch_id, ProductLaunch.is_active.is_(True))
        .first()
    )
    if not launch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upcoming AI product concept not found.",
        )

    normalized_email = email.strip().lower()
    existing = (
        db.query(LaunchInterest)
        .filter(LaunchInterest.launch_id == launch.id, LaunchInterest.email == normalized_email)
        .first()
    )
    if existing:
        if name and name.strip():
            existing.name = name.strip()
        if notes and notes.strip():
            existing.notes = notes.strip()
        if user and existing.user_id is None:
            existing.user_id = user.id
        db.commit()
        db.refresh(existing)
        return existing, False

    row = LaunchInterest(
        launch_id=launch.id,
        user_id=user.id if user else None,
        email=normalized_email,
        name=name.strip() if name and name.strip() else (user.full_name if user else None),
        notes=notes.strip() if notes and notes.strip() else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, True


def subscribe_newsletter(
    db: Session, *, email: str, user: User | None = None
) -> tuple[NewsletterSubscription, bool]:
    """Store a real newsletter subscription in PostgreSQL."""
    normalized = email.strip().lower()
    existing = (
        db.query(NewsletterSubscription)
        .filter(NewsletterSubscription.email == normalized)
        .first()
    )
    if existing:
        existing.is_active = True
        if user and existing.user_id is None:
            existing.user_id = user.id
        db.commit()
        db.refresh(existing)
        return existing, False

    sub = NewsletterSubscription(
        email=normalized,
        user_id=user.id if user else None,
        is_active=True,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub, True
