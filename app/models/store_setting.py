"""Persistent store configuration SQLAlchemy model."""

from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Integer, Numeric, true
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin


class StoreSetting(Base, TimestampMixin):
    """Singleton persistent store configuration stored in PostgreSQL."""

    __tablename__ = "store_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_store_settings_singleton"),
        CheckConstraint(
            "minimum_order_amount >= 0",
            name="ck_store_settings_min_order_nonneg",
        ),
        CheckConstraint("shipping_tier1_min >= 0", name="ck_store_settings_t1_min_nonneg"),
        CheckConstraint("shipping_tier1_max >= 0", name="ck_store_settings_t1_max_nonneg"),
        CheckConstraint("shipping_tier1_charge >= 0", name="ck_store_settings_t1_chg_nonneg"),
        CheckConstraint("shipping_tier2_min >= 0", name="ck_store_settings_t2_min_nonneg"),
        CheckConstraint("shipping_tier2_max >= 0", name="ck_store_settings_t2_max_nonneg"),
        CheckConstraint("shipping_tier2_charge >= 0", name="ck_store_settings_t2_chg_nonneg"),
        CheckConstraint("shipping_tier3_min >= 0", name="ck_store_settings_t3_min_nonneg"),
        CheckConstraint("shipping_tier3_max >= 0", name="ck_store_settings_t3_max_nonneg"),
        CheckConstraint("shipping_tier3_charge >= 0", name="ck_store_settings_t3_chg_nonneg"),
        CheckConstraint("shipping_tier4_min >= 0", name="ck_store_settings_t4_min_nonneg"),
        CheckConstraint("shipping_tier4_charge >= 0", name="ck_store_settings_t4_chg_nonneg"),
        CheckConstraint("return_window_days >= 0", name="ck_store_settings_return_window_nonneg"),
        CheckConstraint("ai_daily_limit_per_user >= 1", name="ck_store_settings_ai_limit_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    minimum_order_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("100.00"),
        server_default="100.00",
    )
    shipping_tier1_min: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("100.00"), server_default="100.00"
    )
    shipping_tier1_max: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("150.00"), server_default="150.00"
    )
    shipping_tier1_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("9.00"), server_default="9.00"
    )
    shipping_tier2_min: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("150.00"), server_default="150.00"
    )
    shipping_tier2_max: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("250.00"), server_default="250.00"
    )
    shipping_tier2_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("19.00"), server_default="19.00"
    )
    shipping_tier3_min: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("250.00"), server_default="250.00"
    )
    shipping_tier3_max: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("350.00"), server_default="350.00"
    )
    shipping_tier3_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("29.00"), server_default="29.00"
    )
    shipping_tier4_min: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("350.00"), server_default="350.00"
    )
    shipping_tier4_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("39.00"), server_default="39.00"
    )
    online_payment_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    shopkeeper_orders_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    return_window_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=7,
        server_default="7",
    )
    ai_assistant_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    ai_chatbot_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    ai_daily_limit_per_user: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=50,
        server_default="50",
    )
