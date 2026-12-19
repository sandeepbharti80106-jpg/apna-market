"""Shop SQLAlchemy model for dynamic storefront stores."""

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import is_image_available

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.order import OrderItem
    from app.models.product import Product
    from app.models.shopkeeper import Shopkeeper

SHOP_PLACEHOLDER_URL = "/static/customer/images/shop-placeholder.svg"


class Shop(Base, TimestampMixin, SoftDeleteMixin):
    """Dynamic storefront shop belonging to a category and optionally owned by a Shopkeeper."""

    __tablename__ = "shops"
    __table_args__ = (
        Index("ix_shops_category_active", "category_id", "is_active", "is_deleted"),
        Index("ix_shops_keeper_active", "shopkeeper_id", "approval_status", "is_active", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    shopkeeper_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("shopkeepers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    approval_status: Mapped[str] = mapped_column(
        String(30), default="approved", server_default="approved", nullable=False, index=True
    )
    commission_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    category: Mapped["Category"] = relationship("Category", back_populates="shops")
    shopkeeper: Mapped["Shopkeeper | None"] = relationship("Shopkeeper", back_populates="shops")
    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="shop", order_by="Product.id"
    )
    order_items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="shop")

    @property
    def is_storefront_visible(self) -> bool:
        """True only when shop, its category, and (if vendor-owned) its shopkeeper are approved & active."""
        if not self.is_active or self.is_deleted or self.approval_status != "approved":
            return False
        if self.category and (not self.category.is_active or self.category.is_deleted):
            return False
        if self.shopkeeper_id is not None:
            sk = self.shopkeeper
            if (
                not sk
                or sk.is_deleted
                or sk.approval_status != "approved"
                or not sk.user
                or not sk.user.is_active
                or sk.user.is_deleted
            ):
                return False
        return True

    @property
    def display_logo_url(self) -> str:
        """Return reachable shop logo URL or default storefront shop placeholder SVG."""
        if is_image_available(self.logo_url):
            return self.logo_url  # type: ignore[return-value]
        return SHOP_PLACEHOLDER_URL
