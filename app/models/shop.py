"""Shop SQLAlchemy model for dynamic storefront stores."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import is_image_available

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.product import Product

SHOP_PLACEHOLDER_URL = "/static/customer/images/shop-placeholder.svg"


class Shop(Base, TimestampMixin, SoftDeleteMixin):
    """Dynamic storefront shop belonging to a category and owning products."""

    __tablename__ = "shops"
    __table_args__ = (
        Index("ix_shops_category_active", "category_id", "is_active", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    category: Mapped["Category"] = relationship("Category", back_populates="shops")
    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="shop", order_by="Product.id"
    )

    @property
    def display_logo_url(self) -> str:
        """Return reachable shop logo URL or default storefront shop placeholder SVG."""
        if is_image_available(self.logo_url):
            return self.logo_url  # type: ignore[return-value]
        return SHOP_PLACEHOLDER_URL
