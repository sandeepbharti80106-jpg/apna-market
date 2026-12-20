"""Order and OrderItem SQLAlchemy models."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.utils.images import PRODUCT_PLACEHOLDER_URL, resolve_image_url

if TYPE_CHECKING:
    from app.models.payment import Payment
    from app.models.product import Product
    from app.models.returns import ReturnRequest
    from app.models.shop import Shop
    from app.models.user import User

ORDER_STATUSES = (
    "pending",
    "confirmed",
    "processing",
    "shipped",
    "delivered",
    "cancelled",
)


class Order(Base, TimestampMixin):
    """Customer order with immutable address and financial snapshots."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("subtotal_mrp >= 0", name="ck_orders_subtotal_mrp_nonneg"),
        CheckConstraint("discount_amount >= 0", name="ck_orders_discount_nonneg"),
        CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_nonneg"),
        CheckConstraint("shipping_charge >= 0", name="ck_orders_shipping_nonneg"),
        CheckConstraint("total_amount >= 0", name="ck_orders_total_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    address_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("addresses.id", ondelete="SET NULL"), nullable=True
    )

    # Immutable shipping snapshot captured at order placement
    shipping_full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    shipping_mobile: Mapped[str] = mapped_column(String(20), nullable=False)
    shipping_address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    shipping_address_line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    shipping_landmark: Mapped[str | None] = mapped_column(String(150), nullable=True)
    shipping_city: Mapped[str] = mapped_column(String(100), nullable=False)
    shipping_state: Mapped[str] = mapped_column(String(100), nullable=False)
    shipping_pincode: Mapped[str] = mapped_column(String(12), nullable=False)

    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    order_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    payment_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)

    subtotal_mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    shipping_charge: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    cancelled_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Mobile delivery confirmation OTP tracking
    delivery_otp_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_otp_encrypted: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivery_otp_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_otp_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    delivery_otp_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    payments: Mapped[list["Payment"]] = relationship(
        "Payment", back_populates="order", cascade="all, delete-orphan", order_by="Payment.id"
    )

    @property
    def delivery_otp_sent(self) -> bool:
        return bool(self.delivery_otp_hash and not self.delivery_otp_verified_at)

    @property
    def masked_shipping_mobile(self) -> str:
        cleaned = (self.shipping_mobile or "").strip()
        if len(cleaned) <= 4:
            return "****"
        return "*" * (len(cleaned) - 4) + cleaned[-4:]


class OrderItem(Base, TimestampMixin):
    """Line item captured at checkout with immutable pricing."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint("original_unit_price >= 0", name="ck_order_items_orig_price_nonneg"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_unit_price_nonneg"),
        CheckConstraint("line_total >= 0", name="ck_order_items_line_total_nonneg"),
        Index("ix_order_items_shop_order", "shop_id", "order_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shop_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("shops.id", ondelete="SET NULL"), nullable=True, index=True
    )
    shop_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_sku: Mapped[str] = mapped_column(String(64), nullable=False)
    product_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    original_unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    item_status: Mapped[str] = mapped_column(
        String(30), default="pending", server_default="pending", nullable=False, index=True
    )
    return_policy_snapshot: Mapped[str] = mapped_column(
        String(30),
        default="non_returnable",
        server_default="non_returnable",
        nullable=False,
    )

    order: Mapped["Order"] = relationship("Order", back_populates="items")
    product: Mapped["Product"] = relationship("Product", back_populates="order_items")
    shop: Mapped["Shop | None"] = relationship("Shop", back_populates="order_items")
    return_requests: Mapped[list["ReturnRequest"]] = relationship(
        "ReturnRequest",
        back_populates="order_item",
        order_by="ReturnRequest.created_at.desc(), ReturnRequest.id.desc()",
    )

    @property
    def display_image_url(self) -> str:
        """Return the best available product thumbnail URL for this order item."""
        candidates: list[str | None] = []
        if self.product_image_url and "product-placeholder.svg" not in self.product_image_url:
            candidates.append(self.product_image_url)
        if self.product is not None and self.product.images:
            candidates.append(self.product.primary_image_url)
            candidates.extend(img.image_url for img in self.product.images)
        return resolve_image_url(candidates, PRODUCT_PLACEHOLDER_URL)
