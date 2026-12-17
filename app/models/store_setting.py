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
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    minimum_order_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("100.00"),
        server_default="100.00",
    )
    online_payment_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
