"""Persistent store settings service backed by PostgreSQL/SQLAlchemy."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.store_setting import StoreSetting
from app.services.payment_service import is_razorpay_configured

DEFAULT_MINIMUM_ORDER_AMOUNT = Decimal("100.00")
DEFAULT_ONLINE_PAYMENT_ENABLED = True
RAZORPAY_MISSING_CREDENTIALS_WARNING = (
    "Razorpay Online Payment is enabled, but RAZORPAY_KEY_ID or RAZORPAY_KEY_SECRET "
    "is not configured. Customers will not be able to pay online until credentials are added."
)


def get_store_settings(db: Session) -> StoreSetting:
    """Fetch singleton store settings row (id=1), creating defaults idempotently if absent."""
    row = db.query(StoreSetting).filter(StoreSetting.id == 1).first()
    if row is not None:
        return row

    row = StoreSetting(
        id=1,
        minimum_order_amount=DEFAULT_MINIMUM_ORDER_AMOUNT,
        online_payment_enabled=DEFAULT_ONLINE_PAYMENT_ENABLED,
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
        return row
    except IntegrityError:
        db.rollback()
        existing = db.query(StoreSetting).filter(StoreSetting.id == 1).first()
        if existing is None:
            raise
        return existing


def update_store_settings(
    db: Session,
    *,
    minimum_order_amount: Decimal | None = None,
    online_payment_enabled: bool | None = None,
) -> StoreSetting:
    """Validate and persist updated order and/or payment settings in PostgreSQL."""
    row = get_store_settings(db)

    if minimum_order_amount is not None:
        normalized = Decimal(str(minimum_order_amount)).quantize(Decimal("0.01"))
        if normalized < Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minimum order amount cannot be negative.",
            )
        row.minimum_order_amount = normalized

    if online_payment_enabled is not None:
        row.online_payment_enabled = bool(online_payment_enabled)

    db.commit()
    db.refresh(row)
    return row


def build_admin_settings_payload(row: StoreSetting) -> dict:
    """Serialize StoreSetting alongside live non-secret Razorpay configuration status."""
    rzp_ready = is_razorpay_configured()
    warning = (
        RAZORPAY_MISSING_CREDENTIALS_WARNING
        if row.online_payment_enabled and not rzp_ready
        else None
    )
    return {
        "id": row.id,
        "minimum_order_amount": Decimal(row.minimum_order_amount).quantize(Decimal("0.01")),
        "online_payment_enabled": bool(row.online_payment_enabled),
        "razorpay_configured": rzp_ready,
        "razorpay_warning": warning,
        "updated_at": row.updated_at,
    }
