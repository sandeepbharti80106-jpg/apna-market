"""Admin Shop Management REST API (/api/admin/shops/*)."""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser
from app.schemas.shop import ShopCreate, ShopResponse, ShopUpdate
from app.services.shop_service import (
    _all_product_counts_by_shop,
    admin_create_shop,
    admin_delete_shop,
    admin_list_shops,
    admin_update_shop,
    serialize_shop,
)
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/admin/shops", tags=["Admin Shops"])


@router.get("", response_model=list[ShopResponse])
def list_admin_shops(
    q: str | None = Query(default=None),
    category_id: int | None = Query(default=None, gt=0),
    status_filter: str | None = Query(default=None, alias="status"),
    approval_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    shops, counts = admin_list_shops(
        db,
        q=q,
        category_id=category_id,
        status_filter=status_filter,
        approval_status=approval_status,
    )
    return [serialize_shop(s, product_count=counts.get(s.id, 0)) for s in shops]


@router.post("", response_model=ShopResponse, status_code=status.HTTP_201_CREATED)
def create_admin_shop(
    payload: ShopCreate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = admin_create_shop(
        db,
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
def get_admin_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = (
        db.query(Shop)
        .filter(Shop.id == shop_id, Shop.is_deleted.is_(False))
        .first()
    )
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.put("/{shop_id}", response_model=ShopResponse)
def update_admin_shop(
    shop_id: int,
    payload: ShopUpdate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    updates = payload.model_dump(exclude_unset=True)
    shop = admin_update_shop(db, shop_id, updates)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.patch("/{shop_id}/toggle", response_model=ShopResponse)
def toggle_admin_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = db.query(Shop).filter(Shop.id == shop_id, Shop.is_deleted.is_(False)).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    shop.is_active = not shop.is_active
    db.commit()
    db.refresh(shop)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.patch("/{shop_id}/suspend", response_model=ShopResponse)
def suspend_admin_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = db.query(Shop).filter(Shop.id == shop_id, Shop.is_deleted.is_(False)).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    shop.approval_status = "suspended"
    shop.is_active = False
    db.commit()
    db.refresh(shop)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.patch("/{shop_id}/reactivate", response_model=ShopResponse)
def reactivate_admin_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = db.query(Shop).filter(Shop.id == shop_id, Shop.is_deleted.is_(False)).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    if shop.shopkeeper_id is not None:
        sk = db.query(Shopkeeper).filter(Shopkeeper.id == shop.shopkeeper_id).first()
        if sk and sk.approval_status != "approved":
            sk.approval_status = "approved"
    shop.approval_status = "approved"
    shop.is_active = True
    db.commit()
    db.refresh(shop)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.post("/{shop_id}/logo", response_model=ShopResponse)
async def upload_admin_shop_logo(
    shop_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    shop = db.query(Shop).filter(Shop.id == shop_id, Shop.is_deleted.is_(False)).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    shop.logo_url = await validate_and_save_image(file, subfolder="shops")
    db.commit()
    db.refresh(shop)
    counts = _all_product_counts_by_shop(db, [shop.id])
    return serialize_shop(shop, product_count=counts.get(shop.id, 0))


@router.delete("/{shop_id}")
def delete_admin_shop(
    shop_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    return admin_delete_shop(db, shop_id)
