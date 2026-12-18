"""Category SQLAlchemy model."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import is_image_available

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.shop import Shop


class Category(Base, TimestampMixin, SoftDeleteMixin):
    """Storefront product category (Grocery, Hardware, Gift, etc.)."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="category", order_by="Product.id"
    )
    shops: Mapped[list["Shop"]] = relationship(
        "Shop", back_populates="category", order_by="Shop.id"
    )

    @property
    def display_image_url(self) -> str | None:
        """Return the category image URL only if reachable, otherwise None for icon fallback."""
        if is_image_available(self.image_url):
            return self.image_url
        return None
