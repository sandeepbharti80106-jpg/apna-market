"""Admin product and inventory management API (/api/admin/products/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product, ProductImage
from app.models.shop import Shop
from app.models.user import AdminUser
from app.schemas.admin import InventoryTransactionResponse
from app.schemas.product import (
    ProductCreate,
    ProductImageResponse,
    ProductResponse,
    ProductUpdate,
    StockAdjustRequest,
)
from app.services.inventory_service import adjust_product_stock
from app.services.product_service import sync_product_specifications
from app.utils.helpers import generate_sku, slugify
from app.utils.images import delete_uploaded_image, validate_and_save_image

router = APIRouter(prefix="/api/admin/products", tags=["Admin Products"])


def _unique_product_slug(db: Session, base_slug: str, exclude_id: int | None = None) -> str:
    candidate = base_slug
    counter = 1
    while True:
        q = db.query(Product).filter(Product.slug == candidate)
        if exclude_id is not None:
            q = q.filter(Product.id != exclude_id)
        if not q.first():
            return candidate
        counter += 1
        candidate = f"{base_slug}-{counter}"


@router.get("", response_model=list[ProductResponse])
def admin_list_products(
    q: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    shop_id: int | None = Query(default=None),
    brand_id: int | None = Query(default=None),
    product_origin: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[Product]:
    query = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.shop),
            joinedload(Product.brand),
            joinedload(Product.specifications),
        )
        .filter(Product.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(term), Product.sku.ilike(term)))
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if shop_id:
        query = query.filter(Product.shop_id == shop_id)
    if brand_id:
        query = query.filter(Product.brand_id == brand_id)
    if product_origin in ("own_brand", "third_party"):
        query = query.filter(Product.product_origin == product_origin)
    if low_stock_only:
        query = query.filter(Product.stock_quantity <= Product.low_stock_threshold)
    return query.order_by(Product.id.desc()).all()


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def admin_create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> Product:
    category = (
        db.query(Category)
        .filter(Category.id == payload.category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    if payload.shop_id is not None:
        shop = (
            db.query(Shop)
            .filter(Shop.id == payload.shop_id, Shop.is_deleted.is_(False))
            .first()
        )
        if not shop:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    effective_origin = payload.product_origin
    if payload.brand_id is not None:
        brand = (
            db.query(Brand)
            .filter(Brand.id == payload.brand_id, Brand.is_deleted.is_(False))
            .first()
        )
        if not brand:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")
        if brand.is_own_brand:
            effective_origin = "own_brand"

    base_slug = slugify(payload.slug or payload.name)
    slug = _unique_product_slug(db, base_slug)
    sku = (payload.sku or generate_sku(category.name[:3])).strip().upper()
    if db.query(Product).filter(Product.sku == sku).first():
        sku = generate_sku(category.name[:3])

    product = Product(
        category_id=payload.category_id,
        shop_id=payload.shop_id,
        brand_id=payload.brand_id,
        product_origin=effective_origin,
        product_type=payload.product_type,
        name=payload.name.strip(),
        slug=slug,
        sku=sku,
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
        stock_quantity=0,
        low_stock_threshold=payload.low_stock_threshold,
        is_active=payload.is_active,
        is_featured=payload.is_featured,
        is_best_seller=payload.is_best_seller,
        is_new_arrival=payload.is_new_arrival,
        return_policy=payload.return_policy,
        seo_title=payload.seo_title,
        seo_description=payload.seo_description,
    )
    db.add(product)
    db.flush()

    if payload.specifications:
        sync_product_specifications(
            db, product, [s.model_dump() for s in payload.specifications]
        )

    if payload.stock_quantity > 0:
        adjust_product_stock(
            db,
            product=product,
            quantity_delta=payload.stock_quantity,
            change_type="initial_stock",
            note="Initial stock on product creation",
            admin_id=admin.id,
        )

    db.commit()
    return (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.shop),
            joinedload(Product.brand),
            joinedload(Product.specifications),
        )
        .filter(Product.id == product.id)
        .first()
    )  # type: ignore[return-value]


@router.put("/{product_id}", response_model=ProductResponse)
def admin_update_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> Product:
    product = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.shop),
            joinedload(Product.brand),
            joinedload(Product.specifications),
        )
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    data = payload.model_dump(exclude_unset=True)
    specs_payload = data.pop("specifications", None)

    if "category_id" in data:
        cat = (
            db.query(Category)
            .filter(Category.id == data["category_id"], Category.is_deleted.is_(False))
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    if "shop_id" in data and data["shop_id"] is not None:
        shop = (
            db.query(Shop)
            .filter(Shop.id == data["shop_id"], Shop.is_deleted.is_(False))
            .first()
        )
        if not shop:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")

    if "brand_id" in data and data["brand_id"] is not None:
        brand = (
            db.query(Brand)
            .filter(Brand.id == data["brand_id"], Brand.is_deleted.is_(False))
            .first()
        )
        if not brand:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")
        if brand.is_own_brand and "product_origin" not in data:
            data["product_origin"] = "own_brand"

    new_orig = data.get("original_price", product.original_price)
    new_disc = data.get("discounted_price", product.discounted_price)
    if new_disc > new_orig:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Discounted price cannot exceed original price.",
        )

    if "slug" in data and data["slug"]:
        data["slug"] = _unique_product_slug(db, slugify(data["slug"]), exclude_id=product.id)

    if "stock_quantity" in data and data["stock_quantity"] is not None:
        target_stock = data.pop("stock_quantity")
        delta = target_stock - product.stock_quantity
        if delta != 0:
            adjust_product_stock(
                db,
                product=product,
                quantity_delta=delta,
                change_type="admin_adjustment",
                note="Stock updated via product edit",
                admin_id=admin.id,
            )

    for key, val in data.items():
        setattr(product, key, val)

    if specs_payload is not None:
        sync_product_specifications(db, product, specs_payload)

    db.commit()
    return (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.shop),
            joinedload(Product.brand),
            joinedload(Product.specifications),
        )
        .filter(Product.id == product.id)
        .first()
    )  # type: ignore[return-value]


@router.patch("/{product_id}/toggle", response_model=ProductResponse)
def admin_toggle_product(
    product_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Product:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    product.is_active = not product.is_active
    db.commit()
    db.refresh(product)
    return product


@router.post("/{product_id}/stock", response_model=InventoryTransactionResponse)
def admin_adjust_stock(
    product_id: int,
    payload: StockAdjustRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    txn = adjust_product_stock(
        db,
        product=product,
        quantity_delta=payload.quantity_delta,
        change_type="admin_adjustment",
        note=payload.note,
        admin_id=admin.id,
    )
    db.commit()
    db.refresh(txn)
    return txn


@router.post(
    "/{product_id}/images",
    response_model=ProductImageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def admin_upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    is_primary: bool = Query(default=False),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> ProductImage:
    product = (
        db.query(Product)
        .options(joinedload(Product.images))
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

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
def admin_set_primary_product_image(
    product_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> ProductImage:
    """Mark an existing product image as the primary storefront image."""
    img = (
        db.query(ProductImage)
        .filter(ProductImage.id == image_id, ProductImage.product_id == product_id)
        .first()
    )
    if not img:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")

    (
        db.query(ProductImage)
        .filter(ProductImage.product_id == product_id)
        .update({"is_primary": False})
    )
    img.is_primary = True
    db.commit()
    db.refresh(img)
    return img


@router.delete("/{product_id}/images/{image_id}")
def admin_delete_product_image(
    product_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    img = (
        db.query(ProductImage)
        .filter(ProductImage.id == image_id, ProductImage.product_id == product_id)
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
            .filter(ProductImage.product_id == product_id, ProductImage.id != image_id)
            .order_by(ProductImage.display_order.asc(), ProductImage.id.asc())
            .first()
        )
        if replacement is not None:
            replacement.is_primary = True
    db.commit()
    delete_uploaded_image(image_url)
    return {"message": "Product image deleted."}


@router.delete("/{product_id}")
def admin_delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    product.is_deleted = True
    product.is_active = False
    product.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Product deleted."}
