"""Brand SQLAlchemy model distinguishing Apna Market own-brand vs third-party AI & gadget brands."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import is_image_available

if TYPE_CHECKING:
    from app.models.ai_catalog import ProductLaunch
    from app.models.product import Product

BRAND_PLACEHOLDER_URL = "/static/customer/images/shop-placeholder.svg"


class Brand(Base, TimestampMixin, SoftDeleteMixin):
    """Hardware / AI technology brand managed dynamically by Admin."""

    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_own_brand: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    products: Mapped[list["Product"]] = relationship("Product", back_populates="brand")
    launches: Mapped[list["ProductLaunch"]] = relationship("ProductLaunch", back_populates="brand")

    @property
    def display_logo_url(self) -> str:
        """Return reachable brand logo URL or clean fallback artwork."""
        if is_image_available(self.logo_url):
            return self.logo_url  # type: ignore[return-value]
        return BRAND_PLACEHOLDER_URL
