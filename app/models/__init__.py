"""Central model exports so Alembic and SQLAlchemy discover all 18 tables."""

from app.models.banner import Banner
from app.models.cart import Cart, CartItem
from app.models.category import Category
from app.models.order import ORDER_STATUSES, Order, OrderItem
from app.models.payment import Payment
from app.models.product import InventoryTransaction, Product, ProductImage
from app.models.shop import Shop
from app.models.store_setting import StoreSetting
from app.models.user import Address, AdminUser, EmailOTP, User
from app.models.wishlist import Wishlist, WishlistItem

__all__ = [
    "User",
    "AdminUser",
    "Address",
    "EmailOTP",
    "Category",
    "Shop",
    "Product",
    "ProductImage",
    "InventoryTransaction",
    "Banner",
    "Cart",
    "CartItem",
    "Wishlist",
    "WishlistItem",
    "Order",
    "OrderItem",
    "ORDER_STATUSES",
    "Payment",
    "StoreSetting",
]
