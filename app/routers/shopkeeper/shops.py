"""Shopkeeper Shop Management REST API (/api/shopkeeper/shops/*)."""

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.shop import ShopCreate, ShopResponse, ShopUpdate
from app.services.shop_service import _all_product_counts_by_shop, serialize_shop
from app.services.shopkeeper_service import (
    create_shopkeeper_shop,
    get_owned_shop_or_error,
    list_shopkeeper_shops,
    toggle_shopkeeper_shop,
    update_shopkeeper_shop,
)
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/shopkeeper/shops", tags=["Shopkeeper Shops"])


@router.get("", response_model=list[ShopResponse])
def list_my_shops(
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> list[dict]:
    shops, counts = list_shopkeeper_shops(db, shopkeeper)
    return [serialize_shop(s, product_count=counts.get(s.id, 0)) for s in shops]


@router.post("", response_model=ShopResponse, status_code=status.HTTP_201_CREATED)
def create_my_shop(
    payload: ShopCreate,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    shop = create_shopkeeper_shop(
        db,
        shopkeeper,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        logo_url=payload.logo_url,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        address=payload.address,
        category_id=payload.category_id,
        is_active=payload.is_active,
    )
    return serialize_shop(shop, product_count=0)


@router.get("/{shop_id}", response_model=ShopResponse)
def get_my_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    shop = get_owned_shop_or_error(db, shopkeeper, shop_id)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.put("/{shop_id}", response_model=ShopResponse)
def update_my_shop(
    shop_id: int,
    payload: ShopUpdate,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    updates = payload.model_dump(exclude_unset=True)
    shop = update_shopkeeper_shop(db, shopkeeper, shop_id, updates)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.patch("/{shop_id}/toggle", response_model=ShopResponse)
def toggle_my_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    shop = toggle_shopkeeper_shop(db, shopkeeper, shop_id)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.post("/{shop_id}/logo", response_model=ShopResponse)
async def upload_my_shop_logo(
    shop_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    shop = get_owned_shop_or_error(db, shopkeeper, shop_id)
    shop.logo_url = await validate_and_save_image(file, subfolder="shops")
    db.commit()
    db.refresh(shop)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))
