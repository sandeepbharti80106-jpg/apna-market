"""Catalog query services for categories, AI products, brands, specs, comparison & search."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.ai_catalog import ProductSpecification, RecentlyViewedProduct
from app.models.banner import Banner
from app.models.category import Category
from app.models.order import OrderItem
from app.models.product import Product
from app.models.user import User
from app.services.ai_service import extract_query_intent, get_personalized_recommendations
from app.services.launch_service import list_public_launches
from app.services.review_service import get_recent_homepage_testimonials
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
    """Return active categories with up to N active products each."""
    categories = get_active_categories(db)
    sections: list[dict] = []
    for cat in categories:
        products = (
            db.query(Product)
            .options(joinedload(Product.images))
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


def _base_storefront_product_query(db: Session):
    return (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.specifications),
            joinedload(Product.reviews),
        )
        .filter(
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
    )


def _single_term_clause(term_like: str):
    return or_(
        Product.name.ilike(term_like),
        Product.short_description.ilike(term_like),
        Product.description.ilike(term_like),
        Product.sku.ilike(term_like),
        Product.product_type.ilike(term_like),
        Product.ai_capabilities.ilike(term_like),
        Product.use_cases.ilike(term_like),
        Product.connectivity.ilike(term_like),
        Product.compatibility.ilike(term_like),
        Category.name.ilike(term_like),
        Product.specifications.any(
            or_(
                ProductSpecification.spec_key.ilike(term_like),
                ProductSpecification.spec_value.ilike(term_like),
            )
        ),
    )


def search_products(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    shop_id: int | None = None,
    brand_id: int | None = None,
    product_origin: str | None = None,
    is_best_seller: bool = False,
    is_new_arrival: bool = False,
    deals_only: bool = False,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort: str = "newest",
    in_stock_only: bool = False,
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Product], int]:
    """Filter, smart-search across names/specs/AI/categories, sort, and paginate active NEXORA products."""
    query = _base_storefront_product_query(db)

    if q and q.strip():
        cleaned_q = q.strip()
        exact_like = f"%{cleaned_q}%"
        intent = extract_query_intent(cleaned_q)
        natural_terms = intent["expanded_terms"]

        word_count = len(cleaned_q.split())
        if word_count >= 3 and natural_terms:
            clauses = [_single_term_clause(exact_like)]
            clauses.extend(_single_term_clause(f"%{t}%") for t in natural_terms[:8])
            query = query.filter(or_(*clauses))
            if max_price is None and intent["max_budget"] is not None:
                query = query.filter(Product.discounted_price <= intent["max_budget"])
            if min_price is None and intent["min_budget"] is not None:
                query = query.filter(Product.discounted_price >= intent["min_budget"])
        else:
            query = query.filter(_single_term_clause(exact_like))

    if category_id is not None:
        query = query.filter(Product.category_id == category_id)

    if is_best_seller:
        query = query.filter(Product.is_best_seller.is_(True))

    if is_new_arrival:
        query = query.filter(Product.is_new_arrival.is_(True))

    if deals_only:
        query = query.filter(Product.discounted_price < Product.original_price)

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
        "best_seller": desc(Product.is_best_seller),
    }
    order_expr = sort_map.get(sort, desc(Product.created_at))

    total = query.count()
    offset = max(page - 1, 0) * page_size
    items = query.order_by(order_expr, Product.id.desc()).offset(offset).limit(page_size).all()
    return items, total


def get_product_detail(db: Session, product_id: int) -> Product | None:
    """Fetch a single active product with images, specs, FAQs, reviews, brand, category & shop."""
    return (
        _base_storefront_product_query(db)
        .options(joinedload(Product.faqs))
        .filter(Product.id == product_id)
        .first()
    )


def get_related_products(
    db: Session, *, product: Product, limit: int = 8
) -> list[Product]:
    """Return related active NEXORA products in the same category excluding current product."""
    return (
        _base_storefront_product_query(db)
        .filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
        )
        .order_by(Product.is_featured.desc(), Product.id.desc())
        .limit(limit)
        .all()
    )


def get_similar_products(
    db: Session, *, product: Product, limit: int = 4
) -> list[Product]:
    """Return similar active NEXORA products in the same category or product type."""
    q = _base_storefront_product_query(db).filter(Product.id != product.id)
    similar_clause = or_(Product.category_id == product.category_id)
    if product.product_type:
        similar_clause = or_(similar_clause, Product.product_type == product.product_type)
    return (
        q.filter(similar_clause)
        .order_by(Product.is_featured.desc(), Product.is_best_seller.desc(), Product.id.desc())
        .limit(limit)
        .all()
    )


def get_frequently_bought_together(
    db: Session, *, product: Product, limit: int = 4
) -> list[Product]:
    """Find products genuinely co-purchased in real historical orders with this product."""
    order_ids = [
        oid
        for (oid,) in (
            db.query(OrderItem.order_id)
            .filter(OrderItem.product_id == product.id)
            .limit(100)
            .all()
        )
    ]
    if not order_ids:
        return []

    co_rows = (
        db.query(OrderItem.product_id, func.count(OrderItem.id).label("cnt"))
        .filter(OrderItem.order_id.in_(order_ids), OrderItem.product_id != product.id)
        .group_by(OrderItem.product_id)
        .order_by(desc("cnt"))
        .limit(limit)
        .all()
    )
    co_ids = [int(pid) for pid, _ in co_rows]
    if not co_ids:
        return []
    prods = _base_storefront_product_query(db).filter(Product.id.in_(co_ids)).all()
    by_id = {p.id: p for p in prods}
    return [by_id[pid] for pid in co_ids if pid in by_id]


def record_product_view(db: Session, *, customer: User | None, product_id: int) -> None:
    """Persist real browsing timestamp for authenticated customer without disturbing guest views."""
    if customer is None:
        return
    now = datetime.now(timezone.utc)
    existing = (
        db.query(RecentlyViewedProduct)
        .filter(
            RecentlyViewedProduct.user_id == customer.id,
            RecentlyViewedProduct.product_id == product_id,
        )
        .first()
    )
    if existing:
        existing.viewed_at = now
    else:
        db.add(
            RecentlyViewedProduct(
                user_id=customer.id,
                product_id=product_id,
                viewed_at=now,
            )
        )
    db.commit()


def get_recently_viewed_products(db: Session, *, customer: User | None, limit: int = 8) -> list[Product]:
    if customer is None:
        return []
    rows = (
        db.query(RecentlyViewedProduct)
        .filter(RecentlyViewedProduct.user_id == customer.id)
        .order_by(desc(RecentlyViewedProduct.viewed_at))
        .limit(limit)
        .all()
    )
    pids = [r.product_id for r in rows]
    if not pids:
        return []
    prods = _base_storefront_product_query(db).filter(Product.id.in_(pids)).all()
    by_id = {p.id: p for p in prods}
    return [by_id[pid] for pid in pids if pid in by_id]


def get_compare_products(db: Session, product_ids: list[int]) -> list[Product]:
    """Load 1-4 active products with full specs and brands in requested order."""
    unique_ids = list(dict.fromkeys([int(pid) for pid in product_ids if pid > 0]))[:4]
    if not unique_ids:
        return []
    rows = _base_storefront_product_query(db).filter(Product.id.in_(unique_ids)).all()
    by_id = {p.id: p for p in rows}
    return [by_id[pid] for pid in unique_ids if pid in by_id]


def get_homepage_showcase_data(db: Session, *, customer: User | None = None) -> dict:
    """Gather real database-backed NEXORA catalog collections, launches, reviews & rec history."""
    base = _base_storefront_product_query(db)
    featured = (
        base.filter(Product.is_featured.is_(True))
        .order_by(Product.id.desc())
        .limit(12)
        .all()
    )
    if not featured:
        featured = (
            base.order_by(Product.is_best_seller.desc(), Product.id.desc())
            .limit(12)
            .all()
        )

    best_sellers = (
        base.filter(Product.is_best_seller.is_(True))
        .order_by(Product.id.desc())
        .limit(8)
        .all()
    )
    new_arrivals = (
        base.filter(Product.is_new_arrival.is_(True))
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(8)
        .all()
    )
    deals_products = (
        base.filter(Product.discounted_price < Product.original_price)
        .order_by((Product.original_price - Product.discounted_price).desc(), Product.id.desc())
        .limit(8)
        .all()
    )

    launches, launch_counts = list_public_launches(db, limit=6)
    recent_reviews = get_recent_homepage_testimonials(db, limit=6)
    recently_viewed = get_recently_viewed_products(db, customer=customer, limit=6)
    personalized = get_personalized_recommendations(db, user=customer, limit=6)

    return {
        "featured_products": featured,
        "best_sellers": best_sellers,
        "new_arrivals": new_arrivals,
        "deals_products": deals_products,
        "upcoming_launches": launches,
        "launch_counts": launch_counts,
        "recent_reviews": recent_reviews,
        "recently_viewed": recently_viewed,
        "personalized_products": personalized,
    }


def sync_product_specifications(
    db: Session, product: Product, specs: list[dict]
) -> None:
    """Replace structured specifications on product creation/update."""
    db.query(ProductSpecification).filter(
        ProductSpecification.product_id == product.id
    ).delete(synchronize_session=False)
    for idx, entry in enumerate(specs):
        key = str(entry.get("spec_key") or "").strip()
        val = str(entry.get("spec_value") or "").strip()
        if not key or not val:
            continue
        grp = (str(entry.get("spec_group") or "").strip()) or None
        order = int(entry.get("display_order", idx))
        db.add(
            ProductSpecification(
                product_id=product.id,
                spec_group=grp,
                spec_key=key,
                spec_value=val,
                display_order=order,
            )
        )
