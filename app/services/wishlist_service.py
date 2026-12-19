"""Customer wishlist management service."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.wishlist import Wishlist, WishlistItem
from app.schemas.wishlist import WishlistItemResponse, WishlistResponse
from app.services.cart_service import add_item_to_cart
from app.services.shop_service import product_visible_shop_clause


def get_or_create_wishlist(db: Session, user_id: int) -> Wishlist:
    wishlist = (
        db.query(Wishlist)
        .options(
            joinedload(Wishlist.items)
            .joinedload(WishlistItem.product)
            .joinedload(Product.images),
            joinedload(Wishlist.items)
            .joinedload(WishlistItem.product)
            .joinedload(Product.shop)
            .joinedload(Shop.category),
            joinedload(Wishlist.items)
            .joinedload(WishlistItem.product)
            .joinedload(Product.shop)
            .joinedload(Shop.shopkeeper)
            .joinedload(Shopkeeper.user),
        )
        .execution_options(populate_existing=True)
        .filter(Wishlist.user_id == user_id)
        .first()
    )
    if wishlist is None:
        wishlist = Wishlist(user_id=user_id)
        db.add(wishlist)
        db.commit()
        db.refresh(wishlist)
    return wishlist


def get_wishlist_summary(db: Session, user_id: int) -> WishlistResponse:
    wishlist = get_or_create_wishlist(db, user_id)
    items: list[WishlistItemResponse] = []
    for wi in wishlist.items:
        prod = wi.product
        inactive_shop = bool(
            prod
            and prod.shop_id is not None
            and (not prod.shop or not prod.shop.is_storefront_visible)
        )
        if not prod or prod.is_deleted or not prod.is_active or inactive_shop:
            continue
        items.append(
            WishlistItemResponse(
                id=wi.id,
                product_id=prod.id,
                product_name=prod.name,
                product_slug=prod.slug,
                image_url=prod.primary_image_url,
                original_price=prod.original_price,
                discounted_price=prod.discounted_price,
                discount_percentage=prod.discount_percentage,
                stock_quantity=prod.stock_quantity,
                is_in_stock=prod.is_in_stock,
            )
        )
    return WishlistResponse(items=items, total_items=len(items))


def add_to_wishlist(db: Session, *, user_id: int, product_id: int) -> WishlistResponse:
    product = (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    wishlist = get_or_create_wishlist(db, user_id)
    existing = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wishlist.id, WishlistItem.product_id == product.id)
        .first()
    )
    if not existing:
        db.add(WishlistItem(wishlist_id=wishlist.id, product_id=product.id))
        db.commit()
    return get_wishlist_summary(db, user_id)


def remove_from_wishlist(db: Session, *, user_id: int, product_id: int) -> WishlistResponse:
    wishlist = get_or_create_wishlist(db, user_id)
    item = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wishlist.id, WishlistItem.product_id == product_id)
        .first()
    )
    if item:
        db.delete(item)
        db.commit()
    return get_wishlist_summary(db, user_id)


def move_wishlist_item_to_cart(db: Session, *, user_id: int, product_id: int) -> dict:
    wishlist = get_or_create_wishlist(db, user_id)
    item = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wishlist.id, WishlistItem.product_id == product_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found in wishlist."
        )

    cart_summary = add_item_to_cart(db, user_id=user_id, product_id=product_id, quantity=1)
    db.delete(item)
    db.commit()
    wishlist_summary = get_wishlist_summary(db, user_id)
    return {
        "message": "Moved to cart.",
        "cart": cart_summary.model_dump(mode="json"),
        "wishlist": wishlist_summary.model_dump(mode="json"),
    }
