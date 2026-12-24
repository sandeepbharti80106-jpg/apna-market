"""Shopkeeper Product & Inventory REST API (/api/shopkeeper/products/*)."""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.product import ProductImage
from app.models.shopkeeper import Shopkeeper
from app.schemas.admin import InventoryTransactionResponse
from app.schemas.product import (
    ProductCreate,
    ProductImageResponse,
    ProductResponse,
    ProductUpdate,
    StockAdjustRequest,
)
from app.schemas.shopkeeper import ShopkeeperQuickPriceStockRequest
from app.services.shopkeeper_service import (
    adjust_shopkeeper_product_stock,
    create_shopkeeper_product,
    delete_shopkeeper_product,
    get_owned_product_or_error,
    list_shopkeeper_products,
    toggle_shopkeeper_product,
    update_shopkeeper_product,
)
from app.utils.images import delete_uploaded_image, validate_and_save_image

router = APIRouter(prefix="/api/shopkeeper/products", tags=["Shopkeeper Products"])


@router.get("", response_model=list[ProductResponse])
def list_my_products(
    q: str | None = Query(default=None),
    category_id: int | None = Query(default=None, gt=0),
    shop_id: int | None = Query(default=None, gt=0),
    stock_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return list_shopkeeper_products(
        db,
        shopkeeper,
        q=q,
        category_id=category_id,
        shop_id=shop_id,
        stock_status=stock_status,
    )


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_my_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return create_shopkeeper_product(
        db,
        shopkeeper,
        category_id=payload.category_id,
        shop_id=payload.shop_id,
        brand_id=payload.brand_id,
        product_origin=payload.product_origin,
        product_type=payload.product_type,
        name=payload.name,
        slug=payload.slug,
        sku=payload.sku,
        short_description=payload.short_description,
        description=payload.description,
        ai_capabilities=payload.ai_capabilities,
        use_cases=payload.use_cases,
        compatibility=payload.compatibility,
        connectivity=payload.connectivity,
        battery_details=payload.battery_details,
        warranty_months=payload.warranty_months,
        shipping_details=payload.shipping_details,
        video_url=payload.video_url,
        manual_url=payload.manual_url,
        setup_guide=payload.setup_guide,
        original_price=payload.original_price,
        discounted_price=payload.discounted_price,
        stock_quantity=payload.stock_quantity,
        low_stock_threshold=payload.low_stock_threshold,
        is_active=payload.is_active,
        is_new_arrival=payload.is_new_arrival,
        return_policy=payload.return_policy,
        seo_title=payload.seo_title,
        seo_description=payload.seo_description,
        specifications=[s.model_dump() for s in payload.specifications] if payload.specifications else None,
    )


@router.get("/{product_id}", response_model=ProductResponse)
def get_my_product(
    product_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return get_owned_product_or_error(db, shopkeeper, product_id)


@router.put("/{product_id}", response_model=ProductResponse)
def update_my_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return update_shopkeeper_product(
        db, shopkeeper, product_id, payload.model_dump(exclude_unset=True)
    )


@router.patch("/{product_id}/quick", response_model=ProductResponse)
def quick_update_my_product_price_stock(
    product_id: int,
    payload: ShopkeeperQuickPriceStockRequest,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return update_shopkeeper_product(
        db, shopkeeper, product_id, payload.model_dump(exclude_unset=True)
    )


@router.patch("/{product_id}/toggle", response_model=ProductResponse)
def toggle_my_product(
    product_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return toggle_shopkeeper_product(db, shopkeeper, product_id)


@router.post("/{product_id}/stock", response_model=InventoryTransactionResponse)
def adjust_my_product_stock(
    product_id: int,
    payload: StockAdjustRequest,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
):
    return adjust_shopkeeper_product_stock(
        db,
        shopkeeper,
        product_id,
        quantity_delta=payload.quantity_delta,
        note=payload.note,
    )


@router.post(
    "/{product_id}/images",
    response_model=ProductImageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_my_product_image(
    product_id: int,
    file: UploadFile = File(...),
    is_primary: bool = Query(default=False),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> ProductImage:
    product = get_owned_product_or_error(db, shopkeeper, product_id)
    image_url = await validate_and_save_image(file, subfolder="products")
    should_be_primary = is_primary or len(product.images) == 0
    if should_be_primary:
        (
            db.query(ProductImage)
            .filter(ProductImage.product_id == product.id)
            .update({"is_primary": False})
        )
    img = ProductImage(
        product_id=product.id,
        image_url=image_url,
        alt_text=product.name,
        is_primary=should_be_primary,
        display_order=len(product.images),
    )
    db.add(img)
    db.commit()
    db.refresh(img)
    return img


@router.patch("/{product_id}/images/{image_id}/primary", response_model=ProductImageResponse)
def set_primary_my_product_image(
    product_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> ProductImage:
    product = get_owned_product_or_error(db, shopkeeper, product_id)
    img = (
        db.query(ProductImage)
        .filter(ProductImage.id == image_id, ProductImage.product_id == product.id)
        .first()
    )
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    (
        db.query(ProductImage)
        .filter(ProductImage.product_id == product.id)
        .update({"is_primary": False})
    )
    img.is_primary = True
    db.commit()
    db.refresh(img)
    return img


@router.delete("/{product_id}/images/{image_id}")
def delete_my_product_image(
    product_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    product = get_owned_product_or_error(db, shopkeeper, product_id)
    img = (
        db.query(ProductImage)
        .filter(ProductImage.id == image_id, ProductImage.product_id == product.id)
        .first()
    )
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    was_primary = img.is_primary
    image_url = img.image_url
    db.delete(img)
    if was_primary:
        replacement = (
            db.query(ProductImage)
            .filter(ProductImage.product_id == product.id, ProductImage.id != image_id)
            .order_by(ProductImage.display_order.asc(), ProductImage.id.asc())
            .first()
        )
        if replacement is not None:
            replacement.is_primary = True
    db.commit()
    delete_uploaded_image(image_url)
    return {"message": "Product image deleted."}


@router.delete("/{product_id}")
def delete_my_product(
    product_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    return delete_shopkeeper_product(db, shopkeeper, product_id)
