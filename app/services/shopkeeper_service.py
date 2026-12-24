"""Multi-vendor Shopkeeper business logic: portal KPIs, shop/product ownership, scoped orders & analytics."""

import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.brand import Brand
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import PRODUCT_RETURN_POLICIES, Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser, User
from app.services.email_service import (
    send_order_status_email,
    send_shopkeeper_status_email,
)
from app.services.inventory_service import adjust_product_stock
from app.services.product_service import sync_product_specifications
from app.services.session_service import revoke_all_user_sessions
from app.services.order_service import issue_delivery_otp, sync_parent_order_status_from_items, verify_delivery_otp_for_order
from app.services.report_service import _revenue_order_filters
from app.services.shop_service import _all_product_counts_by_shop, _unique_shop_slug
from app.utils.helpers import generate_sku, slugify

_ALLOWED_VENDOR_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"confirmed", "processing", "cancelled"},
    "confirmed": {"processing", "shipped", "cancelled"},
    "processing": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def _unique_product_slug(db: Session, base_slug: str, exclude_id: int | None = None) -> str:
    candidate = base_slug or "product"
    counter = 1
    while True:
        q = db.query(Product).filter(Product.slug == candidate)
        if exclude_id is not None:
            q = q.filter(Product.id != exclude_id)
        if not q.first():
            return candidate
        counter += 1
        candidate = f"{base_slug}-{counter}"


def get_shopkeeper_shop_ids(db: Session, shopkeeper_id: int) -> list[int]:
    """Return IDs of all non-deleted shops owned by this shopkeeper."""
    rows = (
        db.query(Shop.id)
        .filter(Shop.shopkeeper_id == shopkeeper_id, Shop.is_deleted.is_(False))
        .order_by(Shop.id.asc())
        .all()
    )
    return [int(r[0]) for r in rows]


def list_shopkeeper_shops(db: Session, shopkeeper: Shopkeeper) -> tuple[list[Shop], dict[int, int]]:
    """Return all non-deleted shops owned by the authenticated shopkeeper."""
    shops = (
        db.query(Shop)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Shop.shopkeeper_id == shopkeeper.id, Shop.is_deleted.is_(False))
        .order_by(Shop.id.asc())
        .all()
    )
    counts = _all_product_counts_by_shop(db, [s.id for s in shops])
    return shops, counts


def get_owned_shop_or_error(db: Session, shopkeeper: Shopkeeper, shop_id: int) -> Shop:
    """Resolve a non-deleted shop strictly verifying ownership on the backend."""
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
    if shop.shopkeeper_id != shopkeeper.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to manage another shopkeeper's shop.",
        )
    return shop


def create_shopkeeper_shop(
    db: Session,
    shopkeeper: Shopkeeper,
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
    """Create a shop owned strictly by the authenticated, approved shopkeeper."""
    cat = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    clean_name = " ".join(name.strip().split())
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Shop name must be at least 2 characters.",
        )
    base_slug = slugify(slug or clean_name)
    unique_slug = _unique_shop_slug(db, base_slug)

    shop = Shop(
        shopkeeper_id=shopkeeper.id,
        name=clean_name,
        slug=unique_slug,
        description=description.strip() if description and description.strip() else None,
        logo_url=logo_url.strip() if logo_url and logo_url.strip() else None,
        contact_email=(
            contact_email.strip()
            if contact_email and contact_email.strip()
            else (shopkeeper.user.email if shopkeeper.user else None)
        ),
        contact_phone=(
            contact_phone.strip()
            if contact_phone and contact_phone.strip()
            else shopkeeper.business_phone
        ),
        address=(
            address.strip()
            if address and address.strip()
            else shopkeeper.business_address
        ),
        category_id=cat.id,
        approval_status="approved" if shopkeeper.approval_status == "approved" else "pending",
        is_active=bool(is_active),
    )
    db.add(shop)
    db.commit()
    db.refresh(shop)
    return shop


def update_shopkeeper_shop(
    db: Session,
    shopkeeper: Shopkeeper,
    shop_id: int,
    updates: dict,
) -> Shop:
    """Update shop details strictly owned by the authenticated shopkeeper."""
    shop = get_owned_shop_or_error(db, shopkeeper, shop_id)

    if "category_id" in updates and updates["category_id"] is not None:
        cat = (
            db.query(Category)
            .filter(Category.id == updates["category_id"], Category.is_deleted.is_(False))
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    if "name" in updates and updates["name"] is not None:
        updates["name"] = " ".join(updates["name"].strip().split())
    if "slug" in updates:
        raw_slug = (updates["slug"] or "").strip()
        if raw_slug:
            updates["slug"] = _unique_shop_slug(db, slugify(raw_slug), exclude_id=shop.id)
        else:
            updates.pop("slug", None)
    for text_field in ("description", "contact_email", "contact_phone", "address"):
        if text_field in updates and updates[text_field] is not None:
            updates[text_field] = updates[text_field].strip() or None

    # Never allow vendor API to alter approval_status or reassign shopkeeper_id
    updates.pop("approval_status", None)
    updates.pop("shopkeeper_id", None)

    for key, val in updates.items():
        setattr(shop, key, val)

    db.commit()
    db.refresh(shop)
    return shop


def toggle_shopkeeper_shop(db: Session, shopkeeper: Shopkeeper, shop_id: int) -> Shop:
    """Toggle open/closed status for an owned shop."""
    shop = get_owned_shop_or_error(db, shopkeeper, shop_id)
    if shop.approval_status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Suspended shops cannot be activated without administrator approval.",
        )
    shop.is_active = not shop.is_active
    db.commit()
    db.refresh(shop)
    return shop


def _validate_vendor_brand_and_origin(
    db: Session,
    *,
    brand_id: int | None,
    product_origin: str | None,
) -> None:
    """Ensure shopkeepers only publish third-party products and non-own brands."""
    if product_origin == "own_brand":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Shopkeepers cannot publish own-brand platform products.",
        )
    if brand_id is not None:
        brand = (
            db.query(Brand)
            .filter(Brand.id == brand_id, Brand.is_deleted.is_(False))
            .first()
        )
        if not brand:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")
        if brand.is_own_brand:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shopkeepers cannot assign products to the platform own brand.",
            )


def get_owned_product_or_error(
    db: Session, shopkeeper: Shopkeeper, product_id: int
) -> Product:
    """Resolve a product verifying strict ownership via shopkeeper's shops."""
    product = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.specifications),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    if product.is_own_brand:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Shopkeepers cannot manage platform own-brand products.",
        )
    owned_ids = set(get_shopkeeper_shop_ids(db, shopkeeper.id))
    if product.shop_id is None or product.shop_id not in owned_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access another vendor's product.",
        )
    return product


def list_shopkeeper_products(
    db: Session,
    shopkeeper: Shopkeeper,
    *,
    q: str | None = None,
    category_id: int | None = None,
    shop_id: int | None = None,
    stock_status: str | None = None,
) -> list[Product]:
    """List products belonging strictly to this shopkeeper's shops."""
    owned_ids = get_shopkeeper_shop_ids(db, shopkeeper.id)
    if not owned_ids:
        return []
    if shop_id is not None and shop_id not in owned_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Selected shop does not belong to your account.",
        )

    query = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.specifications),
            joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Product.shop_id.in_(owned_ids), Product.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(term), Product.sku.ilike(term)))
    if category_id is not None:
        query = query.filter(Product.category_id == category_id)
    if shop_id is not None:
        query = query.filter(Product.shop_id == shop_id)
    if stock_status == "out_of_stock":
        query = query.filter(Product.stock_quantity <= 0)
    elif stock_status == "low_stock":
        query = query.filter(
            Product.stock_quantity > 0,
            Product.stock_quantity <= Product.low_stock_threshold,
        )
    elif stock_status == "in_stock":
        query = query.filter(Product.stock_quantity > 0)
    elif stock_status == "inactive":
        query = query.filter(Product.is_active.is_(False))

    return query.order_by(Product.id.desc()).all()


def create_shopkeeper_product(
    db: Session,
    shopkeeper: Shopkeeper,
    *,
    category_id: int,
    shop_id: int | None,
    name: str,
    slug: str | None,
    sku: str | None,
    short_description: str | None,
    description: str | None,
    original_price: Decimal,
    discounted_price: Decimal,
    stock_quantity: int,
    low_stock_threshold: int,
    is_active: bool,
    return_policy: str = "non_returnable",
    brand_id: int | None = None,
    product_origin: str = "third_party",
    product_type: str | None = None,
    ai_capabilities: str | None = None,
    use_cases: str | None = None,
    compatibility: str | None = None,
    connectivity: str | None = None,
    battery_details: str | None = None,
    warranty_months: int = 0,
    shipping_details: str | None = None,
    video_url: str | None = None,
    manual_url: str | None = None,
    setup_guide: str | None = None,
    is_new_arrival: bool = False,
    seo_title: str | None = None,
    seo_description: str | None = None,
    specifications: list[dict] | None = None,
) -> Product:
    """Create a product inside an owned shop with initial stock audit trail."""
    _validate_vendor_brand_and_origin(
        db, brand_id=brand_id, product_origin=product_origin
    )
    owned_shops, _ = list_shopkeeper_shops(db, shopkeeper)
    if not owned_shops:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please create your shop in Shop Management before adding products.",
        )

    target_shop_id = shop_id if shop_id is not None else owned_shops[0].id
    target_shop = get_owned_shop_or_error(db, shopkeeper, target_shop_id)

    category = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    base_slug = slugify(slug or name)
    final_slug = _unique_product_slug(db, base_slug)
    final_sku = (sku or generate_sku(category.name[:3])).strip().upper()
    if db.query(Product).filter(Product.sku == final_sku).first():
        final_sku = generate_sku(category.name[:3])

    product = Product(
        category_id=category.id,
        shop_id=target_shop.id,
        brand_id=brand_id,
        product_origin="third_party",
        product_type=product_type,
        name=name.strip(),
        slug=final_slug,
        sku=final_sku,
        short_description=short_description,
        description=description,
        ai_capabilities=ai_capabilities,
        use_cases=use_cases,
        compatibility=compatibility,
        connectivity=connectivity,
        battery_details=battery_details,
        warranty_months=max(0, int(warranty_months or 0)),
        shipping_details=shipping_details,
        video_url=video_url,
        manual_url=manual_url,
        setup_guide=setup_guide,
        original_price=original_price,
        discounted_price=discounted_price,
        stock_quantity=0,
        low_stock_threshold=low_stock_threshold,
        is_active=bool(is_active),
        is_featured=False,
        is_best_seller=False,
        is_new_arrival=bool(is_new_arrival),
        seo_title=seo_title,
        seo_description=seo_description,
        return_policy=return_policy if return_policy in PRODUCT_RETURN_POLICIES else "non_returnable",
    )
    db.add(product)
    db.flush()

    if specifications is not None:
        sync_product_specifications(db, product, specifications)

    if stock_quantity > 0:
        adjust_product_stock(
            db,
            product=product,
            quantity_delta=stock_quantity,
            change_type="initial_stock",
            note="Initial stock added by shopkeeper",
            shopkeeper_id=shopkeeper.id,
        )

    db.commit()
    return get_owned_product_or_error(db, shopkeeper, product.id)


def update_shopkeeper_product(
    db: Session,
    shopkeeper: Shopkeeper,
    product_id: int,
    updates: dict,
) -> Product:
    """Update an owned product's metadata, price, stock, category, or owned shop."""
    product = get_owned_product_or_error(db, shopkeeper, product_id)

    if "category_id" in updates and updates["category_id"] is not None:
        cat = (
            db.query(Category)
            .filter(Category.id == updates["category_id"], Category.is_deleted.is_(False))
            .first()
        )
        if not cat:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    if "shop_id" in updates:
        if updates["shop_id"] is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Product must belong to one of your shops.",
            )
        get_owned_shop_or_error(db, shopkeeper, updates["shop_id"])

    # Never allow shopkeeper to mark homepage featured or convert to own_brand
    updates.pop("is_featured", None)
    updates.pop("is_best_seller", None)
    if "product_origin" in updates or "brand_id" in updates:
        _validate_vendor_brand_and_origin(
            db,
            brand_id=updates.get("brand_id"),
            product_origin=updates.get("product_origin"),
        )
    if updates.get("product_origin") is None:
        updates.pop("product_origin", None)

    specs_payload = updates.pop("specifications", None)

    new_orig = updates.get("original_price", product.original_price)
    new_disc = updates.get("discounted_price", product.discounted_price)
    if new_disc > new_orig:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Discounted price cannot exceed original price.",
        )

    if "slug" in updates and updates["slug"]:
        updates["slug"] = _unique_product_slug(db, slugify(updates["slug"]), exclude_id=product.id)

    if "stock_quantity" in updates and updates["stock_quantity"] is not None:
        target_stock = updates.pop("stock_quantity")
        delta = target_stock - product.stock_quantity
        if delta != 0:
            adjust_product_stock(
                db,
                product=product,
                quantity_delta=delta,
                change_type="vendor_adjustment",
                note="Stock updated by shopkeeper",
                shopkeeper_id=shopkeeper.id,
            )

    for key, val in updates.items():
        setattr(product, key, val)

    if specs_payload is not None:
        sync_product_specifications(db, product, specs_payload)

    db.commit()
    return get_owned_product_or_error(db, shopkeeper, product.id)


def adjust_shopkeeper_product_stock(
    db: Session,
    shopkeeper: Shopkeeper,
    product_id: int,
    *,
    quantity_delta: int,
    note: str | None = None,
):
    """Apply atomic stock adjustment for an owned product."""
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .with_for_update()
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    owned_ids = set(get_shopkeeper_shop_ids(db, shopkeeper.id))
    if product.shop_id not in owned_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to adjust another vendor's inventory.",
        )
    txn = adjust_product_stock(
        db,
        product=product,
        quantity_delta=quantity_delta,
        change_type="vendor_adjustment",
        note=note or "Stock adjustment by shopkeeper",
        shopkeeper_id=shopkeeper.id,
    )
    db.commit()
    db.refresh(txn)
    return txn


def toggle_shopkeeper_product(
    db: Session, shopkeeper: Shopkeeper, product_id: int
) -> Product:
    """Activate/deactivate a shopkeeper's owned product."""
    product = get_owned_product_or_error(db, shopkeeper, product_id)
    product.is_active = not product.is_active
    db.commit()
    return get_owned_product_or_error(db, shopkeeper, product.id)


def delete_shopkeeper_product(
    db: Session, shopkeeper: Shopkeeper, product_id: int
) -> dict:
    """Soft-delete a shopkeeper's owned product safely preserving order history."""
    product = get_owned_product_or_error(db, shopkeeper, product_id)
    product.is_deleted = True
    product.is_active = False
    product.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Product deleted."}


def _vendor_slice_status(items: list[OrderItem]) -> str:
    rank = {"pending": 0, "confirmed": 1, "processing": 2, "shipped": 3, "delivered": 4}
    active = [it for it in items if it.item_status != "cancelled"]
    if not active:
        return "cancelled"
    return min(active, key=lambda it: rank.get(it.item_status, 0)).item_status


def _serialize_vendor_order(order: Order, vendor_items: list[OrderItem]) -> dict:
    vendor_subtotal = sum(
        (Decimal(str(it.line_total or "0.00")) for it in vendor_items),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    vendor_status = _vendor_slice_status(vendor_items)
    address_parts = [
        p
        for p in (
            order.shipping_address_line1,
            order.shipping_address_line2,
            order.shipping_landmark,
            order.shipping_city,
            order.shipping_state,
            order.shipping_pincode,
        )
        if p
    ]
    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "created_at": order.created_at,
        "shipping_full_name": order.shipping_full_name,
        "masked_shipping_mobile": order.masked_shipping_mobile,
        "shipping_address": ", ".join(address_parts),
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "order_status": order.order_status,
        "vendor_status": vendor_status,
        "delivery_otp_sent": order.delivery_otp_sent,
        "vendor_subtotal": vendor_subtotal,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "shop_id": it.shop_id,
                "shop_name": it.shop_name,
                "product_name": it.product_name,
                "product_sku": it.product_sku,
                "display_image_url": it.display_image_url,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "line_total": it.line_total,
                "item_status": it.item_status,
            }
            for it in vendor_items
        ],
    }


def list_shopkeeper_orders(
    db: Session,
    shopkeeper: Shopkeeper,
    *,
    order_status: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """Return orders containing items from this shopkeeper's shops (isolated from other shops)."""
    owned_ids = get_shopkeeper_shop_ids(db, shopkeeper.id)
    if not owned_ids:
        return []

    matching_order_ids = [
        int(r[0])
        for r in (
            db.query(OrderItem.order_id)
            .filter(OrderItem.shop_id.in_(owned_ids))
            .distinct()
            .all()
        )
    ]
    if not matching_order_ids:
        return []

    orders = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.images)
        )
        .filter(Order.id.in_(matching_order_ids))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
        .all()
    )

    owned_set = set(owned_ids)
    results: list[dict] = []
    for order in orders:
        vendor_items = [it for it in order.items if it.shop_id in owned_set]
        if not vendor_items:
            continue
        serialized = _serialize_vendor_order(order, vendor_items)
        if order_status and serialized["vendor_status"] != order_status:
            continue
        results.append(serialized)
    return results


def get_shopkeeper_order_detail(
    db: Session, shopkeeper: Shopkeeper, order_id: int
) -> tuple[Order, list[OrderItem]]:
    """Fetch a single order verifying it contains at least one item owned by this shopkeeper."""
    order = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.images),
            joinedload(Order.payments),
            joinedload(Order.user),
        )
        .filter(Order.id == order_id)
        .execution_options(populate_existing=True)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    owned_set = set(get_shopkeeper_shop_ids(db, shopkeeper.id))
    vendor_items = [it for it in order.items if it.shop_id in owned_set]
    if not vendor_items:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view orders that contain no products from your shops.",
        )
    return order, vendor_items


def update_shopkeeper_order_status(
    db: Session,
    shopkeeper: Shopkeeper,
    order_id: int,
    *,
    new_status: str,
    reason: str | None = None,
    delivery_otp: str | None = None,
) -> dict:
    """Advance shopkeeper's scoped items through allowed fulfillment transitions."""
    locked_order = (
        db.query(Order)
        .filter(Order.id == order_id)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if not locked_order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    order, vendor_items = get_shopkeeper_order_detail(db, shopkeeper, order_id)
    current_vendor_status = _vendor_slice_status(vendor_items)

    if new_status == current_vendor_status:
        return _serialize_vendor_order(order, vendor_items)

    allowed_next = _ALLOWED_VENDOR_TRANSITIONS.get(current_vendor_status, set())
    if new_status not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition order items from '{current_vendor_status}' to '{new_status}'.",
        )

    now = datetime.now(timezone.utc)
    prev_master_status = order.order_status

    if new_status == "cancelled":
        was_stock_deducted = order.payment_method == "cod" or order.payment_status == "paid"
        for item in sorted(vendor_items, key=lambda it: it.product_id or 0):
            if item.item_status == "cancelled":
                continue
            if was_stock_deducted:
                product = (
                    db.query(Product)
                    .filter(Product.id == item.product_id)
                    .execution_options(populate_existing=True)
                    .with_for_update()
                    .first()
                )
                if product:
                    adjust_product_stock(
                        db,
                        product=product,
                        quantity_delta=item.quantity,
                        change_type="order_cancellation_restore",
                        note=f"Restored on vendor cancellation for {order.order_number}",
                        shopkeeper_id=shopkeeper.id,
                        order_id=order.id,
                    )
            item.item_status = "cancelled"

        sync_parent_order_status_from_items(db, order)
        if order.order_status == "cancelled":
            order.cancelled_at = now
            order.cancelled_reason = reason or f"Cancelled by vendor ({shopkeeper.business_name})"
            order.delivery_otp_hash = None
            order.delivery_otp_encrypted = None
            for payment in order.payments:
                if payment.status == "captured":
                    payment.status = "refunded"
                    payment.refund_status = "initiated"
                    order.payment_status = "refunded"
                elif payment.status in ("created", "pending"):
                    payment.status = "cancelled"
                    order.payment_status = "cancelled"
    else:
        if new_status == "shipped" and not order.delivery_otp_hash:
            issue_delivery_otp(db, order)
        elif new_status == "delivered":
            if settings.REQUIRE_DELIVERY_OTP and order.delivery_otp_verified_at is None:
                if not delivery_otp:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Customer mobile Delivery OTP is required to mark order as delivered.",
                    )
                verify_delivery_otp_for_order(db, order, delivery_otp)

        for item in vendor_items:
            if item.item_status != "cancelled":
                item.item_status = new_status

        sync_parent_order_status_from_items(db, order)
        if order.order_status == "delivered":
            order.delivered_at = now
            if order.payment_method == "cod":
                order.payment_status = "paid"
                for payment in order.payments:
                    if payment.gateway == "cod":
                        payment.status = "captured"
                        payment.paid_at = now

    db.commit()
    db.refresh(order)

    if order.user and order.order_status != prev_master_status:
        send_order_status_email(
            order.user.email,
            order.user.full_name,
            order.order_number,
            order.order_status,
        )

    owned_set = set(get_shopkeeper_shop_ids(db, shopkeeper.id))
    updated_items = [it for it in order.items if it.shop_id in owned_set]
    return _serialize_vendor_order(order, updated_items)


def send_shopkeeper_delivery_otp(db: Session, shopkeeper: Shopkeeper, order_id: int) -> dict:
    """Allow vendor fulfilling an order containing their products to send/resend delivery OTP."""
    order, _ = get_shopkeeper_order_detail(db, shopkeeper, order_id)
    issue_delivery_otp(db, order)
    db.commit()
    db.refresh(order)
    return {
        "message": f"Delivery OTP sent to {order.masked_shipping_mobile}.",
        "masked_mobile": order.masked_shipping_mobile,
    }


def get_shopkeeper_dashboard_metrics(db: Session, shopkeeper: Shopkeeper) -> dict:
    """Compute vendor-scoped KPI overview, stock alerts, and recent orders."""
    shops, _ = list_shopkeeper_shops(db, shopkeeper)
    owned_ids = [s.id for s in shops]
    if not owned_ids:
        return {
            "shop_count": 0,
            "total_products": 0,
            "active_products": 0,
            "out_of_stock_products": 0,
            "low_stock_products_count": 0,
            "total_orders": 0,
            "total_units_sold": 0,
            "total_sales": Decimal("0.00"),
            "recent_orders": [],
            "low_stock_items": [],
        }

    total_products = (
        db.query(func.count(Product.id))
        .filter(Product.shop_id.in_(owned_ids), Product.is_deleted.is_(False))
        .scalar()
        or 0
    )
    active_products = (
        db.query(func.count(Product.id))
        .filter(
            Product.shop_id.in_(owned_ids),
            Product.is_deleted.is_(False),
            Product.is_active.is_(True),
        )
        .scalar()
        or 0
    )
    out_of_stock_products = (
        db.query(func.count(Product.id))
        .filter(
            Product.shop_id.in_(owned_ids),
            Product.is_deleted.is_(False),
            Product.stock_quantity <= 0,
        )
        .scalar()
        or 0
    )
    low_stock_items = (
        db.query(Product)
        .filter(
            Product.shop_id.in_(owned_ids),
            Product.is_deleted.is_(False),
            Product.stock_quantity <= Product.low_stock_threshold,
        )
        .order_by(Product.stock_quantity.asc(), Product.id.asc())
        .limit(10)
        .all()
    )
    total_orders = (
        db.query(func.count(func.distinct(OrderItem.order_id)))
        .filter(OrderItem.shop_id.in_(owned_ids))
        .scalar()
        or 0
    )

    units_raw, sales_raw = (
        db.query(
            func.coalesce(func.sum(OrderItem.quantity), 0),
            func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            OrderItem.shop_id.in_(owned_ids),
            OrderItem.item_status != "cancelled",
            *_revenue_order_filters(),
        )
        .one()
    )
    recent_orders = list_shopkeeper_orders(db, shopkeeper, limit=8)

    return {
        "shop_count": len(owned_ids),
        "total_products": int(total_products),
        "active_products": int(active_products),
        "out_of_stock_products": int(out_of_stock_products),
        "low_stock_products_count": len(low_stock_items),
        "total_orders": int(total_orders),
        "total_units_sold": int(units_raw or 0),
        "total_sales": Decimal(str(sales_raw or "0.00")).quantize(Decimal("0.01")),
        "recent_orders": recent_orders,
        "low_stock_items": low_stock_items,
    }


def get_shopkeeper_reports(
    db: Session,
    shopkeeper: Shopkeeper,
    *,
    days: int = 30,
) -> dict:
    """Compute vendor-scoped sales reports, best sellers, stock alerts, and daily sales breakdown."""
    overview = get_shopkeeper_dashboard_metrics(db, shopkeeper)
    owned_ids = get_shopkeeper_shop_ids(db, shopkeeper.id)
    if not owned_ids:
        return {
            **overview,
            "days": days,
            "best_sellers": [],
            "out_of_stock_list": [],
            "daily_sales": [],
            "shop_breakdown": [],
        }

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    active_items = (
        db.query(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .options(joinedload(OrderItem.order))
        .filter(
            OrderItem.shop_id.in_(owned_ids),
            OrderItem.item_status != "cancelled",
            Order.created_at >= cutoff,
            *_revenue_order_filters(),
        )
        .order_by(Order.created_at.asc(), OrderItem.id.asc())
        .all()
    )

    daily_map: dict[str, dict] = {}
    daily_orders_seen: dict[str, set[int]] = {}
    shop_map: dict[int, dict] = {}
    shop_orders_seen: dict[int, set[int]] = {}

    for it in active_items:
        day_key = it.order.created_at.strftime("%Y-%m-%d")
        amt = Decimal(str(it.line_total or "0.00")).quantize(Decimal("0.01"))
        if day_key not in daily_map:
            daily_map[day_key] = {
                "period": day_key,
                "orders": 0,
                "units_sold": 0,
                "revenue": Decimal("0.00"),
            }
            daily_orders_seen[day_key] = set()
        if it.order_id not in daily_orders_seen[day_key]:
            daily_orders_seen[day_key].add(it.order_id)
            daily_map[day_key]["orders"] += 1
        daily_map[day_key]["units_sold"] += it.quantity
        daily_map[day_key]["revenue"] += amt

        if it.shop_id is not None:
            if it.shop_id not in shop_map:
                shop_map[it.shop_id] = {
                    "shop_id": it.shop_id,
                    "shop_name": it.shop_name or f"Shop #{it.shop_id}",
                    "orders": 0,
                    "units_sold": 0,
                    "revenue": Decimal("0.00"),
                }
                shop_orders_seen[it.shop_id] = set()
            if it.order_id not in shop_orders_seen[it.shop_id]:
                shop_orders_seen[it.shop_id].add(it.order_id)
                shop_map[it.shop_id]["orders"] += 1
            shop_map[it.shop_id]["units_sold"] += it.quantity
            shop_map[it.shop_id]["revenue"] += amt

    best_seller_rows = (
        db.query(
            OrderItem.product_id,
            OrderItem.product_name,
            func.sum(OrderItem.quantity).label("units_sold"),
            func.sum(OrderItem.line_total).label("revenue"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            OrderItem.shop_id.in_(owned_ids),
            OrderItem.item_status != "cancelled",
            *_revenue_order_filters(),
        )
        .group_by(OrderItem.product_id, OrderItem.product_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(10)
        .all()
    )
    best_sellers = [
        {
            "product_id": r.product_id,
            "product_name": r.product_name,
            "units_sold": int(r.units_sold or 0),
            "revenue": Decimal(str(r.revenue or "0.00")).quantize(Decimal("0.01")),
        }
        for r in best_seller_rows
    ]

    out_of_stock_list = (
        db.query(Product)
        .filter(
            Product.shop_id.in_(owned_ids),
            Product.is_deleted.is_(False),
            Product.stock_quantity <= 0,
        )
        .order_by(Product.id.desc())
        .limit(20)
        .all()
    )

    return {
        **overview,
        "days": days,
        "best_sellers": best_sellers,
        "out_of_stock_list": out_of_stock_list,
        "daily_sales": list(daily_map.values()),
        "shop_breakdown": sorted(shop_map.values(), key=lambda x: x["revenue"], reverse=True),
    }


def admin_list_shopkeepers(
    db: Session,
    *,
    q: str | None = None,
    approval_status: str | None = None,
) -> list[dict]:
    """Return all shopkeeper applications/accounts with shop, product, and sales stats for Admin."""
    query = (
        db.query(Shopkeeper)
        .join(User, Shopkeeper.user_id == User.id)
        .options(
            joinedload(Shopkeeper.user),
            joinedload(Shopkeeper.preferred_category),
            joinedload(Shopkeeper.shops),
        )
        .filter(Shopkeeper.is_deleted.is_(False), User.is_deleted.is_(False))
    )
    if approval_status in ("pending", "approved", "rejected", "suspended"):
        query = query.filter(Shopkeeper.approval_status == approval_status)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Shopkeeper.business_name.ilike(term),
                User.full_name.ilike(term),
                User.email.ilike(term),
                User.mobile_number.ilike(term),
            )
        )
    keepers = query.order_by(Shopkeeper.id.desc()).all()

    results: list[dict] = []
    for sk in keepers:
        shop_ids = [s.id for s in sk.shops if not s.is_deleted]
        prod_count = 0
        orders_count = 0
        total_sales = Decimal("0.00")
        if shop_ids:
            prod_count = (
                db.query(func.count(Product.id))
                .filter(Product.shop_id.in_(shop_ids), Product.is_deleted.is_(False))
                .scalar()
                or 0
            )
            orders_count = (
                db.query(func.count(func.distinct(OrderItem.order_id)))
                .filter(OrderItem.shop_id.in_(shop_ids))
                .scalar()
                or 0
            )
            sales_raw = (
                db.query(func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")))
                .join(Order, OrderItem.order_id == Order.id)
                .filter(
                    OrderItem.shop_id.in_(shop_ids),
                    OrderItem.item_status != "cancelled",
                    *_revenue_order_filters(),
                )
                .scalar()
            )
            total_sales = Decimal(str(sales_raw or "0.00")).quantize(Decimal("0.01"))

        results.append(
            {
                "id": sk.id,
                "user_id": sk.user_id,
                "full_name": sk.user.full_name,
                "email": sk.user.email,
                "mobile_number": sk.user.mobile_number,
                "is_email_verified": bool(sk.user.is_email_verified),
                "is_active": bool(sk.user.is_active),
                "last_login_at": sk.user.last_login_at,
                "approval_status": sk.approval_status,
                "approval_note": sk.approval_note,
                "business_name": sk.business_name,
                "business_phone": sk.business_phone,
                "business_address": sk.business_address,
                "business_description": sk.business_description,
                "preferred_category_id": sk.preferred_category_id,
                "preferred_category_name": sk.preferred_category.name if sk.preferred_category else None,
                "commission_rate": sk.commission_rate,
                "shop_count": len(shop_ids),
                "product_count": int(prod_count),
                "orders_count": int(orders_count),
                "total_sales": total_sales,
                "created_at": sk.created_at,
            }
        )
    return results


def admin_review_shopkeeper(
    db: Session,
    *,
    shopkeeper_id: int,
    admin: AdminUser,
    action: str,
    reason: str | None = None,
) -> dict:
    """Admin action to approve, reject, suspend, or reactivate a shopkeeper and sync shop visibility."""
    if action not in {"approve", "reject", "suspend", "reactivate"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid shopkeeper review action.",
        )

    sk = (
        db.query(Shopkeeper)
        .options(joinedload(Shopkeeper.user), joinedload(Shopkeeper.shops))
        .filter(Shopkeeper.id == shopkeeper_id, Shopkeeper.is_deleted.is_(False))
        .first()
    )
    if not sk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopkeeper not found.")

    now = datetime.now(timezone.utc)
    clean_note = reason.strip() if reason and reason.strip() else None

    if action in {"approve", "reactivate"}:
        sk.approval_status = "approved"
        sk.user.is_active = True
        for shop in sk.shops:
            if not shop.is_deleted:
                shop.approval_status = "approved"
                shop.is_active = True

        active_shops = [s for s in sk.shops if not s.is_deleted]
        if not active_shops and sk.preferred_category_id is not None:
            cat = (
                db.query(Category)
                .filter(Category.id == sk.preferred_category_id, Category.is_deleted.is_(False))
                .first()
            )
            if cat is not None:
                auto_shop = Shop(
                    shopkeeper_id=sk.id,
                    name=sk.business_name,
                    slug=_unique_shop_slug(db, slugify(sk.business_name)),
                    description=sk.business_description,
                    contact_email=sk.user.email,
                    contact_phone=sk.business_phone,
                    address=sk.business_address,
                    category_id=cat.id,
                    approval_status="approved",
                    is_active=True,
                )
                db.add(auto_shop)
    elif action == "reject":
        sk.approval_status = "rejected"
        for shop in sk.shops:
            if not shop.is_deleted:
                shop.approval_status = "suspended"
                shop.is_active = False
        revoke_all_user_sessions(db, user_id=sk.user_id, reason="vendor_rejected")
    elif action == "suspend":
        sk.approval_status = "suspended"
        for shop in sk.shops:
            if not shop.is_deleted:
                shop.approval_status = "suspended"
                shop.is_active = False
        revoke_all_user_sessions(db, user_id=sk.user_id, reason="vendor_suspended")

    sk.approval_note = clean_note
    sk.reviewed_by_admin_id = admin.id
    sk.reviewed_at = now
    db.commit()

    send_shopkeeper_status_email(
        sk.user.email,
        sk.user.full_name,
        sk.business_name,
        sk.approval_status,
        note=clean_note,
    )
    items = admin_list_shopkeepers(db)
    for item in items:
        if item["id"] == sk.id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopkeeper not found.")


# ---------------------------------------------------------------------------
# Future-ready extension interfaces (inactive unless explicitly configured)
# ---------------------------------------------------------------------------


def calculate_vendor_commission_preview(
    gross_amount: Decimal,
    commission_rate_pct: Decimal = Decimal("0.00"),
) -> dict[str, Decimal]:
    """Future-ready helper calculating vendor commission split without altering live checkout."""
    gross = Decimal(str(gross_amount or "0.00")).quantize(Decimal("0.01"))
    rate = Decimal(str(commission_rate_pct or "0.00"))
    if rate <= Decimal("0.00"):
        return {
            "gross_amount": gross,
            "commission_rate": Decimal("0.00"),
            "commission_amount": Decimal("0.00"),
            "net_payout": gross,
        }
    commission = ((gross * rate) / Decimal("100.00")).quantize(Decimal("0.01"))
    net_payout = max(Decimal("0.00"), gross - commission).quantize(Decimal("0.01"))
    return {
        "gross_amount": gross,
        "commission_rate": rate,
        "commission_amount": commission,
        "net_payout": net_payout,
    }


def parse_bulk_product_csv(csv_text: str) -> list[dict]:
    """Future-ready CSV parser validating bulk shopkeeper product import rows."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    parsed: list[dict] = []
    for row in reader:
        if not row or not (row.get("name") or "").strip():
            continue
        parsed.append(
            {
                "name": row["name"].strip(),
                "sku": (row.get("sku") or "").strip() or None,
                "original_price": Decimal(str(row.get("original_price") or "0.00")),
                "discounted_price": Decimal(str(row.get("discounted_price") or "0.00")),
                "stock_quantity": max(0, int(row.get("stock_quantity") or 0)),
            }
        )
    return parsed
