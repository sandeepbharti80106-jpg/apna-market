"""SQLAlchemy models for product Return Requests, Status History, and Refunds."""

from datetime import datetime
from decimal import Decimal
import json
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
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
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.order import Order, OrderItem
    from app.models.product import Product
    from app.models.shop import Shop
    from app.models.user import AdminUser, User

RETURN_REASONS = (
    "damaged_product",
    "wrong_product",
    "defective_product",
    "missing_items",
    "not_as_described",
    "other",
)

RETURN_STATUSES = (
    "requested",
    "approved",
    "rejected",
    "pickup_scheduled",
    "item_received",
    "refund_processing",
    "refunded",
    "closed",
)

RETURN_ITEM_CONDITIONS = ("restockable", "damaged")
REFUND_METHODS = ("razorpay", "cod_cash", "cod_upi", "cod_bank")
REFUND_STATUSES = ("pending", "processing", "completed", "failed")


class ReturnRequest(Base, TimestampMixin):
    """Customer return and refund request tied to a single delivered OrderItem."""

    __tablename__ = "return_requests"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_return_requests_qty_positive"),
        CheckConstraint("refund_amount >= 0", name="ck_return_requests_refund_nonneg"),
        Index("ix_return_requests_user_status", "user_id", "status"),
        Index("ix_return_requests_shop_status", "shop_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    return_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shop_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("shops.id", ondelete="SET NULL"), nullable=True, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_images_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="requested", server_default="requested", nullable=False, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    shopkeeper_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    pickup_scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    pickup_partner_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    item_condition: Mapped[str | None] = mapped_column(String(30), nullable=True)
    restocked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    restocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    restocked_by_role: Mapped[str | None] = mapped_column(String(30), nullable=True)

    refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), server_default="0.00", nullable=False
    )
    refund_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    refund_status: Mapped[str] = mapped_column(
        String(30), default="pending", server_default="pending", nullable=False, index=True
    )
    refund_reference: Mapped[str | None] = mapped_column(String(150), nullable=True)
    refund_idempotency_key: Mapped[str | None] = mapped_column(
        String(120), unique=True, nullable=True
    )
    refund_upi_or_bank_details: Mapped[str | None] = mapped_column(String(300), nullable=True)
    refund_failure_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    refund_initiated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refund_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refund_processed_by_admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )

    order: Mapped["Order"] = relationship("Order")
    order_item: Mapped["OrderItem"] = relationship("OrderItem", back_populates="return_requests")
    user: Mapped["User"] = relationship("User")
    product: Mapped["Product"] = relationship("Product")
    shop: Mapped["Shop | None"] = relationship("Shop")
    processed_by_admin: Mapped["AdminUser | None"] = relationship("AdminUser")
    histories: Mapped[list["ReturnHistory"]] = relationship(
        "ReturnHistory",
        back_populates="return_request",
        order_by="ReturnHistory.created_at.asc(), ReturnHistory.id.asc()",
        cascade="all, delete-orphan",
    )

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


class ReturnHistory(Base, TimestampMixin):
    """Immutable audit timeline entry for a return request's status changes."""

    __tablename__ = "return_status_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    return_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("return_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    return_request: Mapped["ReturnRequest"] = relationship(
        "ReturnRequest", back_populates="histories"
    )
