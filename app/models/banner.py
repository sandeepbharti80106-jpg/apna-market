"""Promotional Banner SQLAlchemy model."""

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin
from app.utils.images import BANNER_PLACEHOLDER_URL, is_image_available


class Banner(Base, TimestampMixin, SoftDeleteMixin):
    """Homepage promotional banner managed by the store owner."""

    __tablename__ = "banners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    badge_text: Mapped[str | None] = mapped_column(String(80), nullable=True)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    link_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    @property
    def display_image_url(self) -> str:
        """Return banner image if reachable, otherwise fall back to placeholder artwork."""
        if is_image_available(self.image_url):
            return self.image_url
        return BANNER_PLACEHOLDER_URL
