"""Shopkeeper SQLAlchemy model for multi-vendor store ownership and approval lifecycle."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.shop import Shop
    from app.models.user import AdminUser, User

SHOPKEEPER_APPROVAL_STATUSES = (
    "pending",
    "approved",
    "rejected",
    "suspended",
)

SHOP_APPROVAL_STATUSES = (
    "pending",
    "approved",
    "suspended",
)


class Shopkeeper(Base, TimestampMixin, SoftDeleteMixin):
    """Vendor profile linked 1-to-1 with User and owning one or more Shops."""

    __tablename__ = "shopkeepers"
    __table_args__ = (
        Index("ix_shopkeepers_status_deleted", "approval_status", "is_deleted"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    approval_status: Mapped[str] = mapped_column(
        String(30), default="pending", server_default="pending", nullable=False, index=True
    )
    approval_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by_admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    business_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    business_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    business_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    business_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Future-ready hooks for marketplace commissions & vendor payouts (inactive by default)
    commission_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), server_default="0.00", nullable=False
    )
    payout_account_info: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="shopkeeper_profile")
    preferred_category: Mapped["Category | None"] = relationship("Category")
    reviewed_by_admin: Mapped["AdminUser | None"] = relationship("AdminUser")
    shops: Mapped[list["Shop"]] = relationship(
        "Shop", back_populates="shopkeeper", order_by="Shop.id"
    )
