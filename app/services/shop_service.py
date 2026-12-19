"""Dynamic storefront & admin shop management service."""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import User
from app.utils.helpers import slugify


def visible_shop_clause():
    """SQLAlchemy expression matching storefront-visible shops (approved, active, non-deleted, approved owner)."""
    approved_owner_exists = exists().where(
        Shopkeeper.id == Shop.shopkeeper_id,
        Shopkeeper.is_deleted.is_(False),
        Shopkeeper.approval_status == "approved",
        User.id == Shopkeeper.user_id,
        User.is_active.is_(True),
        User.is_deleted.is_(False),
    )
    return and_(
        Shop.is_active.is_(True),
        Shop.is_deleted.is_(False),
        Shop.approval_status == "approved",
        or_(Shop.shopkeeper_id.is_(None), approved_owner_exists),
    )


def product_visible_shop_clause():
    """Allow unassigned house products or products in approved, active storefront shops."""
    return or_(
        Product.shop_id.is_(None),
        visible_shop_clause(),
    )


def _unique_shop_slug(db: Session, base_slug: str, exclude_id: int | None = None) -> str:
    candidate = base_slug
    counter = 1
    while True:
        q = db.query(Shop).filter(Shop.slug == candidate)
        if exclude_id is not None:
            q = q.filter(Shop.id != exclude_id)
        if not q.first():
            return candidate
        counter += 1
        candidate = f"{base_slug}-{counter}"


def _active_product_counts_by_shop(db: Session, shop_ids: list[int]) -> dict[int, int]:
    if not shop_ids:
        return {}
    rows = (
        db.query(Product.shop_id, func.count(Product.id))
        .filter(
            Product.shop_id.in_(shop_ids),
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
        )
        .group_by(Product.shop_id)
        .all()
    )
    return {int(sid): int(cnt) for sid, cnt in rows if sid is not None}


def _all_product_counts_by_shop(db: Session, shop_ids: list[int]) -> dict[int, int]:
    if not shop_ids:
        return {}
    rows = (
        db.query(Product.shop_id, func.count(Product.id))
        .filter(Product.shop_id.in_(shop_ids), Product.is_deleted.is_(False))
        .group_by(Product.shop_id)
        .all()
    )
    return {int(sid): int(cnt) for sid, cnt in rows if sid is not None}


def serialize_shop(shop: Shop, *, product_count: int = 0) -> dict:
    owner_name = None
    if shop.shopkeeper and shop.shopkeeper.user and not shop.shopkeeper.is_deleted:
        owner_name = shop.shopkeeper.user.full_name
    return {
        "id": shop.id,
        "shopkeeper_id": shop.shopkeeper_id,
        "owner_name": owner_name,
        "name": shop.name,
        "slug": shop.slug,
        "description": shop.description,
        "logo_url": shop.logo_url,
        "display_logo_url": shop.display_logo_url,
        "contact_email": shop.contact_email,
        "contact_phone": shop.contact_phone,
        "address": shop.address,
        "category_id": shop.category_id,
        "category_name": shop.category.name if shop.category else None,
        "approval_status": shop.approval_status,
        "product_count": product_count,
        "is_active": bool(shop.is_active),
        "created_at": shop.created_at,
        "updated_at": shop.updated_at,
    }


def get_active_shops(
    db: Session,
    *,
    category_id: int | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Shop], dict[int, int], int]:
    """Return active approved non-deleted shops within active categories."""
    query = (
        db.query(Shop)
        .join(Category, Shop.category_id == Category.id)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            visible_shop_clause(),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
        )
    )
    if category_id is not None:
        query = query.filter(Shop.category_id == category_id)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Shop.name.ilike(term),
                Shop.description.ilike(term),
                Category.name.ilike(term),
            )
        )
    total = query.count()
    offset = max(page - 1, 0) * page_size
    shops = query.order_by(Shop.id.asc()).offset(offset).limit(page_size).all()
    counts = _active_product_counts_by_shop(db, [s.id for s in shops])
    return shops, counts, total


def get_active_shop_by_ref(db: Session, shop_ref: str) -> Shop | None:
    """Resolve an active approved non-deleted shop by numeric ID or URL slug."""
    base_q = (
        db.query(Shop)
        .join(Category, Shop.category_id == Category.id)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            visible_shop_clause(),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
        )
    )
    cleaned = (shop_ref or "").strip()
    if cleaned.isdigit():
        return base_q.filter(Shop.id == int(cleaned)).first()
    return base_q.filter(Shop.slug == cleaned).first()


def get_shop_products(
    db: Session,
    *,
    shop_id: int,
    q: str | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Product], int]:
    """Fetch active products strictly scoped to a specific shop."""
    from sqlalchemy import asc, desc

    query = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            Product.shop_id == shop_id,
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
        )
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(term),
                Product.short_description.ilike(term),
                Product.description.ilike(term),
                Product.sku.ilike(term),
            )
        )
    sort_map = {
        "newest": desc(Product.created_at),
        "price_asc": asc(Product.discounted_price),
        "price_desc": desc(Product.discounted_price),
        "name_asc": asc(Product.name),
    }
    order_expr = sort_map.get(sort, desc(Product.created_at))
    total = query.count()
    offset = max(page - 1, 0) * page_size
    items = query.order_by(order_expr, Product.id.desc()).offset(offset).limit(page_size).all()
    return items, total


def admin_list_shops(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    status_filter: str | None = None,
    approval_status: str | None = None,
) -> tuple[list[Shop], dict[int, int]]:
    query = (
        db.query(Shop)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Shop.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Shop.name.ilike(term), Shop.slug.ilike(term)))
    if category_id is not None:
        query = query.filter(Shop.category_id == category_id)
    if status_filter == "active":
        query = query.filter(Shop.is_active.is_(True))
    elif status_filter == "inactive":
        query = query.filter(Shop.is_active.is_(False))
    if approval_status in ("pending", "approved", "suspended"):
        query = query.filter(Shop.approval_status == approval_status)

    shops = query.order_by(Shop.id.desc()).all()
    counts = _all_product_counts_by_shop(db, [s.id for s in shops])
    return shops, counts


def admin_create_shop(
    db: Session,
    *,
    name: str,
    category_id: int,
    slug: str | None = None,
    description: str | None = None,
    logo_url: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    address: str | None = None,
    is_active: bool = True,
) -> Shop:
    cat = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    clean_name = name.strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Shop name must be at least 2 characters.",
        )

    base_slug = slugify(slug or clean_name)
    unique_slug = _unique_shop_slug(db, base_slug)

    shop = Shop(
        name=clean_name,
        slug=unique_slug,
        description=(description.strip() if description and description.strip() else None),
        logo_url=(logo_url.strip() if logo_url and logo_url.strip() else None),
        contact_email=(contact_email.strip() if contact_email and contact_email.strip() else None),
        contact_phone=(contact_phone.strip() if contact_phone and contact_phone.strip() else None),
        address=(address.strip() if address and address.strip() else None),
        category_id=cat.id,
        approval_status="approved",
        is_active=bool(is_active),
    )
    db.add(shop)
    db.commit()
    db.refresh(shop)
    return shop


def admin_update_shop(db: Session, shop_id: int, updates: dict) -> Shop:
    shop = (
        db.query(Shop)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Shop.id == shop_id, Shop.is_deleted.is_(False))
        .first()
    )
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    if "category_id" in updates and updates["category_id"] is not None:
        cat = (
            db.query(Category)
            .filter(Category.id == updates["category_id"], Category.is_deleted.is_(False))
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    if "slug" in updates:
        raw_slug = (updates["slug"] or "").strip()
        if raw_slug:
            updates["slug"] = _unique_shop_slug(db, slugify(raw_slug), exclude_id=shop.id)
        else:
            updates.pop("slug", None)
    if "description" in updates and updates["description"] is not None:
        updates["description"] = updates["description"].strip() or None

    for k, v in updates.items():
        setattr(shop, k, v)

    db.commit()
    db.refresh(shop)
    return shop


def admin_delete_shop(db: Session, shop_id: int) -> dict:
    """Soft-delete shop and detach active products safely while preserving historical orders."""
    shop = (
        db.query(Shop)
        .filter(Shop.id == shop_id, Shop.is_deleted.is_(False))
        .first()
    )
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    shop.is_deleted = True
    shop.is_active = False
    shop.deleted_at = datetime.now(timezone.utc)
    # Keep slug unique space open for recreated names if desired
    shop.slug = f"{shop.slug}-deleted-{shop.id}"

    # Safely detach non-deleted products without deleting products, stock, or order snapshots
    detached_products = (
        db.query(Product)
        .filter(Product.shop_id == shop.id, Product.is_deleted.is_(False))
        .update({"shop_id": None}, synchronize_session=False)
    )

    db.commit()
    return {
        "message": "Shop deleted safely. Associated products were detached and historical orders preserved.",
        "detached_products": int(detached_products or 0),
    }
