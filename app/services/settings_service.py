"""Persistent store settings and dynamic tiered shipping calculation service."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.store_setting import StoreSetting
from app.schemas.settings import _validate_shipping_tiers_consistency
from app.services.payment_service import is_razorpay_configured

DEFAULT_MINIMUM_ORDER_AMOUNT = Decimal("100.00")
DEFAULT_SHIPPING_TIER1_MIN = Decimal("100.00")
DEFAULT_SHIPPING_TIER1_MAX = Decimal("150.00")
DEFAULT_SHIPPING_TIER1_CHARGE = Decimal("9.00")
DEFAULT_SHIPPING_TIER2_MIN = Decimal("150.00")
DEFAULT_SHIPPING_TIER2_MAX = Decimal("250.00")
DEFAULT_SHIPPING_TIER2_CHARGE = Decimal("19.00")
DEFAULT_SHIPPING_TIER3_MIN = Decimal("250.00")
DEFAULT_SHIPPING_TIER3_MAX = Decimal("350.00")
DEFAULT_SHIPPING_TIER3_CHARGE = Decimal("29.00")
DEFAULT_SHIPPING_TIER4_MIN = Decimal("350.00")
DEFAULT_SHIPPING_TIER4_CHARGE = Decimal("39.00")
DEFAULT_ONLINE_PAYMENT_ENABLED = True
DEFAULT_SHOPKEEPER_ORDERS_ENABLED = True
DEFAULT_RETURN_WINDOW_DAYS = 7
DEFAULT_AI_ASSISTANT_ENABLED = True
DEFAULT_AI_CHATBOT_ENABLED = True
DEFAULT_AI_DAILY_LIMIT = 50

RAZORPAY_MISSING_CREDENTIALS_WARNING = (
    "Razorpay Online Payment is enabled, but RAZORPAY_KEY_ID or RAZORPAY_KEY_SECRET "
    "is not configured. Customers will not be able to pay online until credentials are added."
)


def _q2(val: Decimal | int | float | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def get_store_settings(db: Session) -> StoreSetting:
    """Fetch singleton store settings row (id=1), creating defaults idempotently if absent."""
    row = db.query(StoreSetting).filter(StoreSetting.id == 1).first()
    if row is not None:
        return row

    row = StoreSetting(
        id=1,
        minimum_order_amount=DEFAULT_MINIMUM_ORDER_AMOUNT,
        shipping_tier1_min=DEFAULT_SHIPPING_TIER1_MIN,
        shipping_tier1_max=DEFAULT_SHIPPING_TIER1_MAX,
        shipping_tier1_charge=DEFAULT_SHIPPING_TIER1_CHARGE,
        shipping_tier2_min=DEFAULT_SHIPPING_TIER2_MIN,
        shipping_tier2_max=DEFAULT_SHIPPING_TIER2_MAX,
        shipping_tier2_charge=DEFAULT_SHIPPING_TIER2_CHARGE,
        shipping_tier3_min=DEFAULT_SHIPPING_TIER3_MIN,
        shipping_tier3_max=DEFAULT_SHIPPING_TIER3_MAX,
        shipping_tier3_charge=DEFAULT_SHIPPING_TIER3_CHARGE,
        shipping_tier4_min=DEFAULT_SHIPPING_TIER4_MIN,
        shipping_tier4_charge=DEFAULT_SHIPPING_TIER4_CHARGE,
        online_payment_enabled=DEFAULT_ONLINE_PAYMENT_ENABLED,
        shopkeeper_orders_enabled=DEFAULT_SHOPKEEPER_ORDERS_ENABLED,
        return_window_days=DEFAULT_RETURN_WINDOW_DAYS,
        ai_assistant_enabled=DEFAULT_AI_ASSISTANT_ENABLED,
        ai_chatbot_enabled=DEFAULT_AI_CHATBOT_ENABLED,
        ai_daily_limit_per_user=DEFAULT_AI_DAILY_LIMIT,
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


def calculate_dynamic_shipping_charge(
    subtotal: Decimal,
    store_settings: StoreSetting | None = None,
    *,
    minimum_order_amount: Decimal | None = None,
) -> Decimal:
    """Compute backend shipping charge strictly from persistent configured shipping tiers."""
    amount = _q2(subtotal)
    if store_settings is not None:
        min_order = _q2(
            minimum_order_amount
            if minimum_order_amount is not None
            else store_settings.minimum_order_amount
        )
        t1_min = _q2(store_settings.shipping_tier1_min)
        t1_max = _q2(store_settings.shipping_tier1_max)
        t1_charge = _q2(store_settings.shipping_tier1_charge)
        t2_max = _q2(store_settings.shipping_tier2_max)
        t2_charge = _q2(store_settings.shipping_tier2_charge)
        t3_max = _q2(store_settings.shipping_tier3_max)
        t3_charge = _q2(store_settings.shipping_tier3_charge)
        t4_charge = _q2(store_settings.shipping_tier4_charge)
    else:
        min_order = _q2(
            minimum_order_amount if minimum_order_amount is not None else DEFAULT_MINIMUM_ORDER_AMOUNT
        )
        t1_min = DEFAULT_SHIPPING_TIER1_MIN
        t1_max = DEFAULT_SHIPPING_TIER1_MAX
        t1_charge = DEFAULT_SHIPPING_TIER1_CHARGE
        t2_max = DEFAULT_SHIPPING_TIER2_MAX
        t2_charge = DEFAULT_SHIPPING_TIER2_CHARGE
        t3_max = DEFAULT_SHIPPING_TIER3_MAX
        t3_charge = DEFAULT_SHIPPING_TIER3_CHARGE
        t4_charge = DEFAULT_SHIPPING_TIER4_CHARGE

    if amount < min_order or amount < t1_min:
        return Decimal("0.00")
    if amount <= t1_max:
        return t1_charge
    if amount <= t2_max:
        return t2_charge
    if amount <= t3_max:
        return t3_charge
    return t4_charge


def is_shopkeeper_orders_enabled(db: Session) -> bool:
    """Return whether Shopkeepers are currently permitted to access Shop Orders."""
    return bool(get_store_settings(db).shopkeeper_orders_enabled)


def update_store_settings(
    db: Session,
    *,
    minimum_order_amount: Decimal | None = None,
    online_payment_enabled: bool | None = None,
    shopkeeper_orders_enabled: bool | None = None,
    return_window_days: int | None = None,
    ai_assistant_enabled: bool | None = None,
    ai_chatbot_enabled: bool | None = None,
    ai_daily_limit_per_user: int | None = None,
    shipping_fields: dict[str, Decimal] | None = None,
) -> StoreSetting:
    """Validate and persist updated order, shipping, and/or payment settings in PostgreSQL."""
    row = get_store_settings(db)

    if shipping_fields is not None:
        normalized_map = {k: _q2(v) for k, v in shipping_fields.items()}
        for val in normalized_map.values():
            if val < Decimal("0.00"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Shipping amounts and charges cannot be negative.",
                )
        try:
            _validate_shipping_tiers_consistency(
                minimum_order_amount=normalized_map["minimum_order_amount"],
                t1_min=normalized_map["shipping_tier1_min"],
                t1_max=normalized_map["shipping_tier1_max"],
                t2_min=normalized_map["shipping_tier2_min"],
                t2_max=normalized_map["shipping_tier2_max"],
                t3_min=normalized_map["shipping_tier3_min"],
                t3_max=normalized_map["shipping_tier3_max"],
                t4_min=normalized_map["shipping_tier4_min"],
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        for field_name, field_val in normalized_map.items():
            setattr(row, field_name, field_val)
    elif minimum_order_amount is not None:
        normalized = _q2(minimum_order_amount)
        if normalized < Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minimum order amount cannot be negative.",
            )
        row.minimum_order_amount = normalized

    if online_payment_enabled is not None:
        row.online_payment_enabled = bool(online_payment_enabled)

    if shopkeeper_orders_enabled is not None:
        row.shopkeeper_orders_enabled = bool(shopkeeper_orders_enabled)

    if return_window_days is not None:
        if return_window_days < 0 or return_window_days > 365:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Return window must be between 0 and 365 days.",
            )
        row.return_window_days = int(return_window_days)

    if ai_assistant_enabled is not None:
        row.ai_assistant_enabled = bool(ai_assistant_enabled)

    if ai_chatbot_enabled is not None:
        row.ai_chatbot_enabled = bool(ai_chatbot_enabled)

    if ai_daily_limit_per_user is not None:
        if ai_daily_limit_per_user < 1 or ai_daily_limit_per_user > 5000:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="AI daily limit must be between 1 and 5000 requests.",
            )
        row.ai_daily_limit_per_user = int(ai_daily_limit_per_user)

    db.commit()
    db.refresh(row)
    return row


def reset_shipping_settings_to_defaults(db: Session) -> StoreSetting:
    """Restore default minimum order and 4-tier shipping thresholds while preserving payment toggle."""
    row = get_store_settings(db)
    row.minimum_order_amount = DEFAULT_MINIMUM_ORDER_AMOUNT
    row.shipping_tier1_min = DEFAULT_SHIPPING_TIER1_MIN
    row.shipping_tier1_max = DEFAULT_SHIPPING_TIER1_MAX
    row.shipping_tier1_charge = DEFAULT_SHIPPING_TIER1_CHARGE
    row.shipping_tier2_min = DEFAULT_SHIPPING_TIER2_MIN
    row.shipping_tier2_max = DEFAULT_SHIPPING_TIER2_MAX
    row.shipping_tier2_charge = DEFAULT_SHIPPING_TIER2_CHARGE
    row.shipping_tier3_min = DEFAULT_SHIPPING_TIER3_MIN
    row.shipping_tier3_max = DEFAULT_SHIPPING_TIER3_MAX
    row.shipping_tier3_charge = DEFAULT_SHIPPING_TIER3_CHARGE
    row.shipping_tier4_min = DEFAULT_SHIPPING_TIER4_MIN
    row.shipping_tier4_charge = DEFAULT_SHIPPING_TIER4_CHARGE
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
        "minimum_order_amount": _q2(row.minimum_order_amount),
        "shipping_tier1_min": _q2(row.shipping_tier1_min),
        "shipping_tier1_max": _q2(row.shipping_tier1_max),
        "shipping_tier1_charge": _q2(row.shipping_tier1_charge),
        "shipping_tier2_min": _q2(row.shipping_tier2_min),
        "shipping_tier2_max": _q2(row.shipping_tier2_max),
        "shipping_tier2_charge": _q2(row.shipping_tier2_charge),
        "shipping_tier3_min": _q2(row.shipping_tier3_min),
        "shipping_tier3_max": _q2(row.shipping_tier3_max),
        "shipping_tier3_charge": _q2(row.shipping_tier3_charge),
        "shipping_tier4_min": _q2(row.shipping_tier4_min),
        "shipping_tier4_charge": _q2(row.shipping_tier4_charge),
        "online_payment_enabled": bool(row.online_payment_enabled),
        "shopkeeper_orders_enabled": bool(row.shopkeeper_orders_enabled),
        "return_window_days": int(row.return_window_days),
        "ai_assistant_enabled": bool(row.ai_assistant_enabled),
        "ai_chatbot_enabled": bool(row.ai_chatbot_enabled),
        "ai_daily_limit_per_user": int(row.ai_daily_limit_per_user),
        "ai_configured": settings.is_ai_configured,
        "ai_provider": settings.AI_PROVIDER.strip() if settings.is_ai_configured else "",
        "razorpay_configured": rzp_ready,
        "razorpay_warning": warning,
        "updated_at": row.updated_at,
    }
