"""Admin Store Settings, Dynamic Shipping & Sales Reset API (/api/admin/settings)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.ai_catalog import AIInteractionLog
from app.models.user import AdminUser
from app.schemas.settings import (
    AdminShippingSettingsRequest,
    AdminStoreSettingsResponse,
    AdminStoreSettingsUpdateRequest,
    SalesResetRequest,
    SalesResetResponse,
)
from app.services.sales_reset_service import reset_sales_data
from app.services.settings_service import (
    build_admin_settings_payload,
    get_store_settings,
    reset_shipping_settings_to_defaults,
    update_store_settings,
)

router = APIRouter(prefix="/api/admin/settings", tags=["Admin Settings"])


@router.get("", response_model=AdminStoreSettingsResponse)
def admin_get_settings(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Return persistent store order, shipping, and payment settings."""
    row = get_store_settings(db)
    return build_admin_settings_payload(row)


@router.put("", response_model=AdminStoreSettingsResponse)
def admin_update_settings(
    payload: AdminStoreSettingsUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Update persistent store order, shipping, and/or payment settings in PostgreSQL."""
    shipping_fields = None
    if payload.shipping_tier1_min is not None:
        shipping_fields = {
            "minimum_order_amount": payload.minimum_order_amount,  # type: ignore[dict-item]
            "shipping_tier1_min": payload.shipping_tier1_min,
            "shipping_tier1_max": payload.shipping_tier1_max,  # type: ignore[dict-item]
            "shipping_tier1_charge": payload.shipping_tier1_charge,  # type: ignore[dict-item]
            "shipping_tier2_min": payload.shipping_tier2_min,  # type: ignore[dict-item]
            "shipping_tier2_max": payload.shipping_tier2_max,  # type: ignore[dict-item]
            "shipping_tier2_charge": payload.shipping_tier2_charge,  # type: ignore[dict-item]
            "shipping_tier3_min": payload.shipping_tier3_min,  # type: ignore[dict-item]
            "shipping_tier3_max": payload.shipping_tier3_max,  # type: ignore[dict-item]
            "shipping_tier3_charge": payload.shipping_tier3_charge,  # type: ignore[dict-item]
            "shipping_tier4_min": payload.shipping_tier4_min,  # type: ignore[dict-item]
            "shipping_tier4_charge": payload.shipping_tier4_charge,  # type: ignore[dict-item]
        }

    row = update_store_settings(
        db,
        minimum_order_amount=payload.minimum_order_amount,
        online_payment_enabled=payload.online_payment_enabled,
        shopkeeper_orders_enabled=payload.shopkeeper_orders_enabled,
        return_window_days=payload.return_window_days,
        ai_assistant_enabled=payload.ai_assistant_enabled,
        ai_chatbot_enabled=payload.ai_chatbot_enabled,
        ai_daily_limit_per_user=payload.ai_daily_limit_per_user,
        shipping_fields=shipping_fields,
    )
    return build_admin_settings_payload(row)


@router.put("/shipping", response_model=AdminStoreSettingsResponse)
def admin_update_shipping_settings(
    payload: AdminShippingSettingsRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Validate and save all dynamic shipping thresholds and tier charges persistently."""
    row = update_store_settings(
        db,
        shipping_fields=payload.model_dump(),
    )
    return build_admin_settings_payload(row)


@router.post("/shipping/reset", response_model=AdminStoreSettingsResponse)
def admin_reset_shipping_settings(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Restore default minimum order and 4 shipping tiers without touching payment toggle."""
    row = reset_shipping_settings_to_defaults(db)
    return build_admin_settings_payload(row)


@router.post("/reset-sales", response_model=SalesResetResponse)
def admin_reset_sales_data(
    payload: SalesResetRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    """Verify backup creation & RESET SALES phrase, then clear all historical sales transactions."""
    return reset_sales_data(
        db,
        admin_email=admin.email,
        confirmation_phrase=payload.confirmation_phrase,
    )


@router.get("/ai-logs")
def admin_list_ai_interaction_logs(
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    """Return recent AI interaction & fallback audit logs without exposing customer secrets."""
    logs = (
        db.query(AIInteractionLog)
        .order_by(AIInteractionLog.created_at.desc(), AIInteractionLog.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "user_id": log.user_id,
            "feature": log.feature,
            "query_text": log.query_text,
            "used_llm": bool(log.used_llm),
            "status": log.status,
            "error_message": log.error_message,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]
