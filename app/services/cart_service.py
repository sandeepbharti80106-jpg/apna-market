"""Shopping cart service with Decimal totals, shipping calculation, and stock validation."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.cart import Cart, CartItem
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.store_setting import StoreSetting
from app.schemas.cart import CartItemResponse, CartSummaryResponse
from app.services.settings_service import (
    DEFAULT_MINIMUM_ORDER_AMOUNT,
    calculate_dynamic_shipping_charge,
    get_store_settings,
)
from app.services.shop_service import product_visible_shop_clause
from app.utils.helpers import format_inr


def format_minimum_order_message(minimum_order_amount: Decimal) -> str:
    """Format canonical customer-facing minimum order warning message."""
    return f"Minimum order amount is {format_inr(minimum_order_amount)}."


def calculate_shipping_charge(
    subtotal: Decimal,
    *,
    minimum_order_amount: Decimal = DEFAULT_MINIMUM_ORDER_AMOUNT,
    store_settings: StoreSetting | None = None,
) -> Decimal:
    """Compute backend shipping charge strictly from persistent configured shipping tiers."""
    return calculate_dynamic_shipping_charge(
        subtotal,
        store_settings=store_settings,
        minimum_order_amount=minimum_order_amount,
    )


def get_or_create_cart(db: Session, user_id: int) -> Cart:
    """Return user's Cart or create one if missing."""
    cart = (
        db.query(Cart)
        .options(
            joinedload(Cart.items).joinedload(CartItem.product).joinedload(Product.images),
            joinedload(Cart.items).joinedload(CartItem.product).joinedload(Product.shop).joinedload(Shop.category),
            joinedload(Cart.items).joinedload(CartItem.product).joinedload(Product.shop).joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .execution_options(populate_existing=True)
        .filter(Cart.user_id == user_id)
        .first()
    )
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _summarize_line_items(
    line_tuples: list[tuple[int, Product | None, int]],
    *,
    minimum_order_amount: Decimal = DEFAULT_MINIMUM_ORDER_AMOUNT,
    store_settings: StoreSetting | None = None,
) -> CartSummaryResponse:
    """Compute server-side Decimal pricing, discounts, shipping, and stock availability."""
    item_responses: list[CartItemResponse] = []
    total_items = 0
    subtotal_mrp = Decimal("0.00")
    subtotal = Decimal("0.00")
    has_stock_issues = False

    for line_id, prod, qty in line_tuples:
        inactive_shop = bool(
            prod and prod.shop_id is not None and (not prod.shop or not prod.shop.is_storefront_visible)
        )
        if not prod or prod.is_deleted or not prod.is_active or inactive_shop:
            has_stock_issues = True
            continue
        is_available = prod.stock_quantity >= qty and prod.stock_quantity > 0
        if not is_available:
            has_stock_issues = True

        line_mrp = (prod.original_price * qty).quantize(Decimal("0.01"))
        line_total = (prod.discounted_price * qty).quantize(Decimal("0.01"))
        line_savings = (line_mrp - line_total).quantize(Decimal("0.01"))

        total_items += qty
        subtotal_mrp += line_mrp
        subtotal += line_total

        item_responses.append(
            CartItemResponse(
                id=line_id,
                product_id=prod.id,
                product_name=prod.name,
                product_slug=prod.slug,
                image_url=prod.primary_image_url,
                original_price=prod.original_price,
                discounted_price=prod.discounted_price,
                discount_percentage=prod.discount_percentage,
                quantity=qty,
                stock_quantity=prod.stock_quantity,
                is_available=is_available,
                line_mrp_total=line_mrp,
                line_total=line_total,
                line_savings=line_savings,
            )
        )

    min_order = Decimal(str(minimum_order_amount)).quantize(Decimal("0.01"))
    discount_amount = (subtotal_mrp - subtotal).quantize(Decimal("0.01"))
    shipping_charge = calculate_shipping_charge(
        subtotal,
        minimum_order_amount=min_order,
        store_settings=store_settings,
    )
    meets_minimum_order = subtotal >= min_order
    remaining_for_minimum_order = max(
        Decimal("0.00"), (min_order - subtotal).quantize(Decimal("0.01"))
    )
    minimum_order_message = (
        format_minimum_order_message(min_order)
        if Decimal("0.00") < subtotal < min_order
        else None
    )
    final_amount = (subtotal + shipping_charge).quantize(Decimal("0.01"))

    return CartSummaryResponse(
        items=item_responses,
        total_items=total_items,
        subtotal_mrp=subtotal_mrp,
        discount_amount=discount_amount,
        subtotal=subtotal,
        shipping_charge=shipping_charge,
        free_shipping_threshold=settings.FREE_SHIPPING_THRESHOLD,
        minimum_order_amount=min_order,
        remaining_for_minimum_order=remaining_for_minimum_order,
        meets_minimum_order=meets_minimum_order,
        minimum_order_message=minimum_order_message,
        final_amount=final_amount,
        has_stock_issues=has_stock_issues,
    )


def build_cart_summary(db: Session, user_id: int) -> CartSummaryResponse:
    """Compute server-side Decimal pricing for the customer's cart."""
    cart = get_or_create_cart(db, user_id)
    store_settings = get_store_settings(db)
    return _summarize_line_items(
        [(ci.id, ci.product, ci.quantity) for ci in cart.items],
        minimum_order_amount=Decimal(store_settings.minimum_order_amount),
        store_settings=store_settings,
    )


def build_buy_now_summary(
    db: Session, *, product_id: int, quantity: int = 1
) -> CartSummaryResponse:
    """Compute server-side Decimal summary for direct single-product Buy Now checkout."""
    product = _get_sellable_product(db, product_id)
    store_settings = get_store_settings(db)
    return _summarize_line_items(
        [(product.id, product, quantity)],
        minimum_order_amount=Decimal(store_settings.minimum_order_amount),
        store_settings=store_settings,
    )


def _get_sellable_product(db: Session, product_id: int) -> Product:
    product = (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .options(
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
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found or currently unavailable.",
        )
    return product


def add_item_to_cart(
    db: Session, *, user_id: int, product_id: int, quantity: int
) -> CartSummaryResponse:
    """Add product to cart or increment quantity while enforcing available stock."""
    product = _get_sellable_product(db, product_id)
    if product.stock_quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{product.name}' is currently out of stock.",
        )

    cart = get_or_create_cart(db, user_id)
    existing = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.product_id == product.id)
        .first()
    )
    target_qty = (existing.quantity if existing else 0) + quantity
    if target_qty > product.stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only {product.stock_quantity} unit(s) of '{product.name}' available in stock.",
        )

    if existing:
        existing.quantity = target_qty
    else:
        db.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=target_qty))

    db.commit()
    return build_cart_summary(db, user_id)


def update_cart_item_quantity(
    db: Session, *, user_id: int, item_id: int, quantity: int
) -> CartSummaryResponse:
    """Update a cart line item quantity or remove if quantity is 0."""
    cart = get_or_create_cart(db, user_id)
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found.")

    if quantity <= 0:
        db.delete(item)
        db.commit()
        return build_cart_summary(db, user_id)

    product = _get_sellable_product(db, item.product_id)
    if quantity > product.stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only {product.stock_quantity} unit(s) available in stock.",
        )

    item.quantity = quantity
    db.commit()
    return build_cart_summary(db, user_id)


def remove_cart_item(db: Session, *, user_id: int, item_id: int) -> CartSummaryResponse:
    """Remove an item from the customer's cart."""
    cart = get_or_create_cart(db, user_id)
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found.")
    db.delete(item)
    db.commit()
    return build_cart_summary(db, user_id)


def clear_cart(db: Session, *, user_id: int) -> None:
    """Delete all items from the customer's cart."""
    cart = get_or_create_cart(db, user_id)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    db.commit()
