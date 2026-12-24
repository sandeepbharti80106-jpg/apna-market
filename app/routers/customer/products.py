"""Public storefront API routes for products, categories, and banners."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.category import Category
from app.models.user import User
from app.schemas.banner import BannerResponse
from app.schemas.brand import ProductReviewCreateRequest, ProductReviewResponse
from app.schemas.category import CategoryResponse
from app.schemas.product import ProductListResponse, ProductResponse
from app.services.product_service import (
    get_active_banners,
    get_active_categories,
    get_compare_products,
    get_product_detail,
    get_related_products,
    search_products,
)
from app.services.review_service import (
    create_or_update_review,
    list_product_reviews,
    serialize_review,
)

products_router = APIRouter(prefix="/api/products", tags=["Products"])
categories_router = APIRouter(prefix="/api/categories", tags=["Categories"])


@categories_router.get("", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db)) -> list[Category]:
    return get_active_categories(db)


@categories_router.get("/{category_id}", response_model=CategoryResponse)
def get_category(category_id: int, db: Session = Depends(get_db)) -> Category:
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
        )
        .first()
    )
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")
    return category


@products_router.get("", response_model=ProductListResponse)
def list_products(
    q: str | None = Query(default=None, max_length=120),
    category_id: int | None = Query(default=None, gt=0),
    shop_id: int | None = Query(default=None, gt=0),
    brand_id: int | None = Query(default=None, gt=0),
    product_origin: str | None = Query(default=None, pattern=r"^(own_brand|third_party)$"),
    is_best_seller: bool = Query(default=False),
    is_new_arrival: bool = Query(default=False),
    deals_only: bool = Query(default=False),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    sort: str = Query(
        default="newest", pattern=r"^(newest|price_asc|price_desc|name_asc|best_seller)$"
    ),
    in_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    items, total = search_products(
        db,
        q=q,
        category_id=category_id,
        shop_id=shop_id,
        brand_id=brand_id,
        product_origin=product_origin,
        is_best_seller=is_best_seller,
        is_new_arrival=is_new_arrival,
        deals_only=deals_only,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        in_stock_only=in_stock_only,
        page=page,
        page_size=page_size,
    )
    return ProductListResponse(
        items=[ProductResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@products_router.get("/banners", response_model=list[BannerResponse])
def list_public_banners(db: Session = Depends(get_db)):
    return get_active_banners(db)


@products_router.get("/compare", response_model=list[ProductResponse])
def compare_products(
    ids: str = Query(..., description="Comma-separated 2 to 4 product IDs"),
    db: Session = Depends(get_db),
):
    parsed_ids = [int(x.strip()) for x in ids.split(",") if x.strip().isdigit()]
    if len(parsed_ids) < 2 or len(parsed_ids) > 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select 2 to 4 products to compare.",
        )
    return get_compare_products(db, parsed_ids)


@products_router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return product


@products_router.get("/{product_id}/reviews", response_model=list[ProductReviewResponse])
def get_product_reviews_api(product_id: int, db: Session = Depends(get_db)):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return [serialize_review(r) for r in list_product_reviews(db, product.id)]


@products_router.post(
    "/{product_id}/reviews",
    response_model=ProductReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_product_review_api(
    product_id: int,
    payload: ProductReviewCreateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
):
    rev = create_or_update_review(
        db,
        customer=customer,
        product_id=product_id,
        rating=payload.rating,
        title=payload.title,
        comment=payload.comment,
    )
    return serialize_review(rev)


@products_router.get("/{product_id}/related", response_model=list[ProductResponse])
def list_related_products(product_id: int, db: Session = Depends(get_db)):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return get_related_products(db, product=product)
