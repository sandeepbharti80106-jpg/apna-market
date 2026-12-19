"""Catalog query services for categories, products, banners, and search."""

from decimal import Decimal

from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, joinedload

from app.models.banner import Banner
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.services.shop_service import product_visible_shop_clause


def get_active_banners(db: Session) -> list[Banner]:
    """Return active non-deleted banners sorted by display_order."""
    return (
        db.query(Banner)
        .filter(Banner.is_active.is_(True), Banner.is_deleted.is_(False))
        .order_by(Banner.display_order.asc(), Banner.id.asc())
        .all()
    )


def get_active_categories(db: Session) -> list[Category]:
    """Return active non-deleted storefront categories in display order."""
    return (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )


def get_homepage_category_sections(
    db: Session, *, per_category_limit: int = 12
) -> list[dict]:
    """Return active categories with up to 12 active products each for the wireframe home."""
    categories = get_active_categories(db)
    sections: list[dict] = []
    for cat in categories:
        products = (
            db.query(Product)
            .outerjoin(Shop, Product.shop_id == Shop.id)
            .options(
                joinedload(Product.images),
                joinedload(Product.shop).joinedload(Shop.category),
                joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
            )
            .filter(
                Product.category_id == cat.id,
                Product.is_active.is_(True),
                Product.is_deleted.is_(False),
                product_visible_shop_clause(),
            )
            .order_by(Product.is_featured.desc(), Product.id.desc())
            .limit(per_category_limit)
            .all()
        )
        total_in_cat = (
            db.query(Product)
            .outerjoin(Shop, Product.shop_id == Shop.id)
            .filter(
                Product.category_id == cat.id,
                Product.is_active.is_(True),
                Product.is_deleted.is_(False),
                product_visible_shop_clause(),
            )
            .count()
        )
        sections.append(
            {
                "category": cat,
                "products": products,
                "total_count": total_in_cat,
            }
        )
    return sections


def search_products(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    shop_id: int | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "newest",
    in_stock_only: bool = False,
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Product], int]:
    """Filter, search, sort, and paginate active products in active categories & shops."""
    query = (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
            product_visible_shop_clause(),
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
                Category.name.ilike(term),
                Shop.name.ilike(term),
            )
        )

    if category_id is not None:
        query = query.filter(Product.category_id == category_id)

    if shop_id is not None:
        query = query.filter(Product.shop_id == shop_id)

    if min_price is not None:
        query = query.filter(Product.discounted_price >= min_price)

    if max_price is not None:
        query = query.filter(Product.discounted_price <= max_price)

    if in_stock_only:
        query = query.filter(Product.stock_quantity > 0)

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


def get_product_detail(db: Session, product_id: int) -> Product | None:
    """Fetch a single active product with images, category, and approved active shop."""
    return (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            Product.id == product_id,
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
        .first()
    )


def get_related_products(
    db: Session, *, product: Product, limit: int = 8
) -> list[Product]:
    """Return related active products in the same category/shop excluding the current product."""
    q = (
        db.query(Product)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .options(
            joinedload(Product.images),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
    )
    if product.shop_id is not None:
        q = q.filter(Product.shop_id == product.shop_id)
    return q.order_by(Product.is_featured.desc(), Product.id.desc()).limit(limit).all()
