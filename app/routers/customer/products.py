"""Public storefront API routes for products, categories, and banners."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.category import Category
from app.schemas.banner import BannerResponse
from app.schemas.category import CategoryResponse
from app.schemas.product import ProductListResponse, ProductResponse
from app.services.product_service import (
    get_active_banners,
    get_active_categories,
    get_product_detail,
    get_related_products,
    search_products,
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
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    sort: str = Query(default="newest", pattern=r"^(newest|price_asc|price_desc|name_asc)$"),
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


@products_router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return product


@products_router.get("/{product_id}/related", response_model=list[ProductResponse])
def list_related_products(product_id: int, db: Session = Depends(get_db)):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return get_related_products(db, product=product)
