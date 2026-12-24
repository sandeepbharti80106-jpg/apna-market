"""Brand CRUD and public showcase queries with own-brand vs third-party separation."""

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.services.shop_service import product_visible_shop_clause
from app.utils.helpers import slugify


def _unique_brand_slug(db: Session, base_slug: str, exclude_id: int | None = None) -> str:
    candidate = base_slug
    counter = 1
    while True:
        q = db.query(Brand).filter(Brand.slug == candidate)
        if exclude_id is not None:
            q = q.filter(Brand.id != exclude_id)
        if not q.first():
            return candidate
        counter += 1
        candidate = f"{base_slug}-{counter}"


def _active_product_counts_by_brand(db: Session, brand_ids: list[int]) -> dict[int, int]:
    if not brand_ids:
        return {}
    rows = (
        db.query(Product.brand_id, func.count(Product.id))
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .filter(
            Product.brand_id.in_(brand_ids),
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
        .group_by(Product.brand_id)
        .all()
    )
    return {int(bid): int(cnt) for bid, cnt in rows if bid is not None}


def _all_product_counts_by_brand(db: Session, brand_ids: list[int]) -> dict[int, int]:
    if not brand_ids:
        return {}
    rows = (
        db.query(Product.brand_id, func.count(Product.id))
        .filter(Product.brand_id.in_(brand_ids), Product.is_deleted.is_(False))
        .group_by(Product.brand_id)
        .all()
    )
    return {int(bid): int(cnt) for bid, cnt in rows if bid is not None}


def serialize_brand(brand: Brand, *, product_count: int = 0) -> dict:
    return {
        "id": brand.id,
        "name": brand.name,
        "slug": brand.slug,
        "description": brand.description,
        "logo_url": brand.logo_url,
        "display_logo_url": brand.display_logo_url,
        "website_url": brand.website_url,
        "is_own_brand": bool(brand.is_own_brand),
        "is_active": bool(brand.is_active),
        "product_count": int(product_count),
        "created_at": brand.created_at,
        "updated_at": brand.updated_at,
    }


def list_public_brands(db: Session, *, own_only: bool | None = None) -> tuple[list[Brand], dict[int, int]]:
    q = db.query(Brand).filter(Brand.is_deleted.is_(False), Brand.is_active.is_(True))
    if own_only is True:
        q = q.filter(Brand.is_own_brand.is_(True))
    elif own_only is False:
        q = q.filter(Brand.is_own_brand.is_(False))
    brands = q.order_by(Brand.is_own_brand.desc(), Brand.name.asc()).all()
    counts = _active_product_counts_by_brand(db, [b.id for b in brands])
    return brands, counts


def get_public_brand_by_ref(db: Session, ref: str) -> Brand | None:
    query = db.query(Brand).filter(Brand.is_deleted.is_(False), Brand.is_active.is_(True))
    if ref.isdigit():
        return query.filter(Brand.id == int(ref)).first()
    return query.filter(Brand.slug == ref.strip().lower()).first()


def admin_list_brands(db: Session, *, q: str | None = None) -> tuple[list[Brand], dict[int, int]]:
    query = db.query(Brand).filter(Brand.is_deleted.is_(False))
    if q and q.strip():
        query = query.filter(Brand.name.ilike(f"%{q.strip()}%"))
    brands = query.order_by(Brand.is_own_brand.desc(), Brand.id.desc()).all()
    counts = _all_product_counts_by_brand(db, [b.id for b in brands])
    return brands, counts


def admin_create_brand(
    db: Session,
    *,
    name: str,
    slug: str | None = None,
    description: str | None = None,
    logo_url: str | None = None,
    website_url: str | None = None,
    is_own_brand: bool = False,
    is_active: bool = True,
) -> Brand:
    clean_name = " ".join(name.strip().split())
    existing = (
        db.query(Brand)
        .filter(Brand.name == clean_name, Brand.is_deleted.is_(False))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A brand with this name already exists.",
        )

    final_slug = _unique_brand_slug(db, slugify(slug or clean_name))
    brand = Brand(
        name=clean_name,
        slug=final_slug,
        description=description.strip() if description and description.strip() else None,
        logo_url=logo_url.strip() if logo_url and logo_url.strip() else None,
        website_url=website_url.strip() if website_url and website_url.strip() else None,
        is_own_brand=bool(is_own_brand),
        is_active=bool(is_active),
    )
    db.add(brand)
    db.commit()
    db.refresh(brand)
    return brand


def admin_update_brand(db: Session, brand_id: int, updates: dict) -> Brand:
    brand = db.query(Brand).filter(Brand.id == brand_id, Brand.is_deleted.is_(False)).first()
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")

    if "name" in updates and updates["name"]:
        clean = " ".join(updates["name"].strip().split())
        dup = (
            db.query(Brand)
            .filter(Brand.name == clean, Brand.id != brand.id, Brand.is_deleted.is_(False))
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another brand with this name already exists.",
            )
        updates["name"] = clean

    if "slug" in updates and updates["slug"]:
        updates["slug"] = _unique_brand_slug(db, slugify(updates["slug"]), exclude_id=brand.id)

    for key, val in updates.items():
        setattr(brand, key, val)

    db.commit()
    db.refresh(brand)
    return brand


def admin_delete_brand(db: Session, brand_id: int) -> None:
    brand = db.query(Brand).filter(Brand.id == brand_id, Brand.is_deleted.is_(False)).first()
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")

    db.query(Product).filter(Product.brand_id == brand.id).update(
        {"brand_id": None}, synchronize_session=False
    )
    brand.soft_delete()
    brand.is_active = False
    db.commit()
