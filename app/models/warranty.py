"""SQLAlchemy models for Product Registration and Warranty Claim management."""

from datetime import datetime
import json
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.order import Order, OrderItem
    from app.models.product import Product
    from app.models.user import User

PRODUCT_REGISTRATION_STATUSES = ("pending", "verified", "rejected")
WARRANTY_CLAIM_STATUSES = (
    "submitted",
    "under_review",
    "approved",
    "replacement_scheduled",
    "repaired",
    "rejected",
    "closed",
)


class ProductRegistration(Base, TimestampMixin):
    """Customer-registered purchased smart gadget with hashed serial & server warranty expiry."""

    __tablename__ = "product_registrations"
    __table_args__ = (
        CheckConstraint("warranty_months >= 0", name="ck_prod_reg_warranty_months_nonneg"),
        Index("ix_prod_reg_user_product", "user_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    registration_number: Mapped[str] = mapped_column(
        String(40), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Keyed HMAC hash prevents duplicate serial registration while never leaking raw serials
    serial_number_hash: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    serial_last4: Mapped[str] = mapped_column(String(16), nullable=False)
    purchase_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    warranty_months: Mapped[int] = mapped_column(Integer, nullable=False)
    warranty_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    verification_status: Mapped[str] = mapped_column(
        String(30), default="verified", server_default="verified", nullable=False, index=True
    )
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User")
    order: Mapped["Order"] = relationship("Order")
    order_item: Mapped["OrderItem"] = relationship("OrderItem")
    product: Mapped["Product"] = relationship("Product")
    claims: Mapped[list["WarrantyClaim"]] = relationship(
        "WarrantyClaim",
        back_populates="registration",
        order_by="WarrantyClaim.created_at.desc(), WarrantyClaim.id.desc()",
        cascade="all, delete-orphan",
    )

    @property
    def masked_serial(self) -> str:
        return f"****{self.serial_last4}" if self.serial_last4 else "****"


class WarrantyClaim(Base, TimestampMixin):
    """Customer warranty service/replacement claim linked to a registered gadget."""

    __tablename__ = "warranty_claims"
    __table_args__ = (
        Index("ix_warranty_claims_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    claim_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    registration_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("product_registrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    issue_title: Mapped[str] = mapped_column(String(200), nullable=False)
    issue_description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_images_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="submitted", server_default="submitted", nullable=False, index=True
    )
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    registration: Mapped["ProductRegistration"] = relationship(
        "ProductRegistration", back_populates="claims"
    )
    user: Mapped["User"] = relationship("User")
    product: Mapped["Product"] = relationship("Product")

    @property
    def evidence_images(self) -> list[str]:
        if not self.evidence_images_json:
            return []
        try:
            data = json.loads(self.evidence_images_json)
            if isinstance(data, list):
                return [str(x) for x in data if x]
        except Exception:
            pass
        return []
