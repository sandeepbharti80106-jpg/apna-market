"""Public customer API routes for dynamic Storefront Shops (/api/shops/*)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.product import ProductResponse
from app.schemas.shop import ShopListResponse, ShopResponse
from app.services.shop_service import (
    _active_product_counts_by_shop,
    get_active_shop_by_ref,
    get_active_shops,
    get_shop_products,
    serialize_shop,
)

router = APIRouter(prefix="/api/shops", tags=["Shops"])


@router.get("", response_model=ShopListResponse)
def list_public_shops(
    category_id: int | None = Query(default=None, gt=0),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    db: Session = Depends(get_db),
) -> ShopListResponse:
    shops, counts, total = get_active_shops(
        db,
        category_id=category_id,
        q=q,
        page=page,
        page_size=page_size,
    )
    items = [ShopResponse(**serialize_shop(s, product_count=counts.get(s.id, 0))) for s in shops]
    return ShopListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{shop_ref}")
def get_public_shop_detail(
    shop_ref: str,
    q: str | None = Query(default=None, max_length=120),
    sort: str = Query(default="newest", pattern=r"^(newest|price_asc|price_desc|name_asc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    db: Session = Depends(get_db),
) -> dict:
    shop = get_active_shop_by_ref(db, shop_ref)
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    counts = _active_product_counts_by_shop(db, [shop.id])
    products, total = get_shop_products(
        db,
        shop_id=shop.id,
        q=q,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return {
        "shop": ShopResponse(**serialize_shop(shop, product_count=counts.get(shop.id, 0))).model_dump(mode="json"),
        "products": [ProductResponse.model_validate(p).model_dump(mode="json") for p in products],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
