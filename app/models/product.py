"""Product, ProductImage, and InventoryTransaction SQLAlchemy models."""

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import PRODUCT_PLACEHOLDER_URL, resolve_image_url

if TYPE_CHECKING:
    from app.models.ai_catalog import ProductFAQ, ProductReview, ProductSpecification
    from app.models.brand import Brand
    from app.models.category import Category
    from app.models.order import OrderItem
    from app.models.shop import Shop


PRODUCT_RETURN_POLICIES = ("non_returnable", "returnable")
PRODUCT_ORIGINS = ("own_brand", "third_party")


class Product(Base, TimestampMixin, SoftDeleteMixin):
    """Single-seller product catalog item."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("original_price >= 0", name="ck_products_original_price_nonneg"),
        CheckConstraint("discounted_price >= 0", name="ck_products_discounted_price_nonneg"),
        CheckConstraint(
            "discounted_price <= original_price",
            name="ck_products_discount_lte_original",
        ),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_nonneg"),
        CheckConstraint("warranty_months >= 0", name="ck_products_warranty_nonneg"),
        Index("ix_products_category_active", "category_id", "is_active", "is_deleted"),
        Index("ix_products_shop_active", "shop_id", "is_active", "is_deleted"),
        Index("ix_products_brand_origin", "brand_id", "product_origin", "is_active", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shop_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("shops.id", ondelete="SET NULL"), nullable=True, index=True
    )
    brand_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("brands.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_origin: Mapped[str] = mapped_column(
        String(20), default="third_party", server_default="third_party", nullable=False, index=True
    )
    product_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True, nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    short_description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discounted_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    stock_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    return_policy: Mapped[str] = mapped_column(
        String(30),
        default="non_returnable",
        server_default="non_returnable",
        nullable=False,
    )
    ai_capabilities: Mapped[str | None] = mapped_column(Text, nullable=True)
    use_cases: Mapped[str | None] = mapped_column(Text, nullable=True)
    compatibility: Mapped[str | None] = mapped_column(String(500), nullable=True)
    connectivity: Mapped[str | None] = mapped_column(String(300), nullable=True)
    battery_details: Mapped[str | None] = mapped_column(String(300), nullable=True)
    warranty_months: Mapped[int] = mapped_column(
        Integer, default=12, server_default="12", nullable=False
    )
    shipping_details: Mapped[str | None] = mapped_column(String(300), nullable=True)
    video_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    manual_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    setup_guide: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_best_seller: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False, index=True
    )
    is_new_arrival: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False, index=True
    )
    seo_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    seo_description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    category: Mapped["Category"] = relationship("Category", back_populates="products")
    shop: Mapped["Shop | None"] = relationship("Shop", back_populates="products")
    brand: Mapped["Brand | None"] = relationship("Brand", back_populates="products")
    specifications: Mapped[list["ProductSpecification"]] = relationship(
        "ProductSpecification",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductSpecification.display_order.asc(), ProductSpecification.id.asc()",
    )
    faqs: Mapped[list["ProductFAQ"]] = relationship(
        "ProductFAQ",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductFAQ.display_order.asc(), ProductFAQ.id.asc()",
    )
    reviews: Mapped[list["ProductReview"]] = relationship(
        "ProductReview",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductReview.created_at.desc(), ProductReview.id.desc()",
    )
    images: Mapped[list["ProductImage"]] = relationship(
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="desc(ProductImage.is_primary), ProductImage.display_order, ProductImage.id",
    )
    inventory_transactions: Mapped[list["InventoryTransaction"]] = relationship(
        "InventoryTransaction",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="desc(InventoryTransaction.created_at)",
    )
    order_items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="product")

    @property
    def discount_percentage(self) -> int:
        if self.original_price <= Decimal("0") or self.discounted_price >= self.original_price:
            return 0
        pct = ((self.original_price - self.discounted_price) / self.original_price) * Decimal("100")
        return int(round(float(pct)))

    @property
    def primary_image_url(self) -> str:
        if self.images:
            return resolve_image_url(
                [img.image_url for img in self.images],
                PRODUCT_PLACEHOLDER_URL,
            )
        return PRODUCT_PLACEHOLDER_URL

    @property
    def is_in_stock(self) -> bool:
        return self.stock_quantity > 0

    @property
    def is_returnable(self) -> bool:
        return self.return_policy == "returnable"

    @property
    def is_low_stock(self) -> bool:
        return 0 < self.stock_quantity <= self.low_stock_threshold

    @property
    def shop_name(self) -> str | None:
        if self.shop and self.shop.is_storefront_visible:
            return self.shop.name
        return None

    @property
    def display_brand_name(self) -> str:
        if self.brand and not self.brand.is_deleted:
            return self.brand.name
        if self.product_origin == "own_brand":
            return "Apna Market"
        return ""

    @property
    def is_own_brand(self) -> bool:
        if self.product_origin == "own_brand":
            return True
        return bool(self.brand and not self.brand.is_deleted and self.brand.is_own_brand)

    @property
    def approved_reviews(self) -> list["ProductReview"]:
        return [r for r in self.reviews if r.is_approved]

    @property
    def review_count(self) -> int:
        return len(self.approved_reviews)

    @property
    def average_rating(self) -> float:
        revs = self.approved_reviews
        if not revs:
            return 0.0
        return round(sum(r.rating for r in revs) / len(revs), 1)


class ProductImage(Base, TimestampMixin):
    """Product gallery image metadata."""

    __tablename__ = "product_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    product: Mapped["Product"] = relationship("Product", back_populates="images")


class InventoryTransaction(Base, TimestampMixin):
    """Audit trail for all product stock changes."""

    __tablename__ = "inventory_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    shopkeeper_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("shopkeepers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    change_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    new_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    product: Mapped["Product"] = relationship("Product", back_populates="inventory_transactions")
