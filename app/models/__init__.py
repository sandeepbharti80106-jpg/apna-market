"""Central model exports so Alembic and SQLAlchemy discover all 22 tables."""

from app.models.ai_catalog import (
    AI_FEATURES,
    LAUNCH_STATUSES,
    AIInteractionLog,
    LaunchInterest,
    NewsletterSubscription,
    ProductFAQ,
    ProductLaunch,
    ProductReview,
    ProductSpecification,
    RecentlyViewedProduct,
)
from app.models.banner import Banner
from app.models.brand import Brand
from app.models.cart import Cart, CartItem
from app.models.category import Category
from app.models.order import ORDER_STATUSES, Order, OrderItem
from app.models.payment import Payment
from app.models.product import (
    PRODUCT_ORIGINS,
    PRODUCT_RETURN_POLICIES,
    InventoryTransaction,
    Product,
    ProductImage,
)
from app.models.returns import (
    REFUND_METHODS,
    REFUND_STATUSES,
    RETURN_ITEM_CONDITIONS,
    RETURN_REASONS,
    RETURN_STATUSES,
    ReturnHistory,
    ReturnRequest,
)
from app.models.shop import Shop
from app.models.shopkeeper import SHOP_APPROVAL_STATUSES, SHOPKEEPER_APPROVAL_STATUSES, Shopkeeper
from app.models.store_setting import StoreSetting
from app.models.support import SUPPORT_CATEGORIES, SUPPORT_STATUSES, SupportMessage, SupportTicket
from app.models.user import Address, AdminSession, AdminUser, EmailOTP, User, UserSession
from app.models.warranty import (
    PRODUCT_REGISTRATION_STATUSES,
    WARRANTY_CLAIM_STATUSES,
    ProductRegistration,
    WarrantyClaim,
)
from app.models.wishlist import Wishlist, WishlistItem

__all__ = [
    "User",
    "UserSession",
    "AdminUser",
    "AdminSession",
    "Shopkeeper",
    "SHOPKEEPER_APPROVAL_STATUSES",
    "SHOP_APPROVAL_STATUSES",
    "Address",
    "EmailOTP",
    "Category",
    "Brand",
    "Shop",
    "Product",
    "ProductImage",
    "ProductSpecification",
    "ProductFAQ",
    "ProductReview",
    "RecentlyViewedProduct",
    "ProductLaunch",
    "LaunchInterest",
    "LAUNCH_STATUSES",
    "NewsletterSubscription",
    "AIInteractionLog",
    "AI_FEATURES",
    "InventoryTransaction",
    "PRODUCT_RETURN_POLICIES",
    "PRODUCT_ORIGINS",
    "ProductRegistration",
    "WarrantyClaim",
    "PRODUCT_REGISTRATION_STATUSES",
    "WARRANTY_CLAIM_STATUSES",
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
    "SupportTicket",
    "SupportMessage",
    "SUPPORT_CATEGORIES",
    "SUPPORT_STATUSES",
    "ReturnRequest",
    "ReturnHistory",
    "RETURN_REASONS",
    "RETURN_STATUSES",
    "RETURN_ITEM_CONDITIONS",
    "REFUND_METHODS",
    "REFUND_STATUSES",
]
