"""Admin Store Settings REST API (/api/admin/settings)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.settings import (
    AdminStoreSettingsResponse,
    AdminStoreSettingsUpdateRequest,
)
from app.services.settings_service import (
    build_admin_settings_payload,
    get_store_settings,
    update_store_settings,
)

router = APIRouter(prefix="/api/admin/settings", tags=["Admin Settings"])


@router.get("", response_model=AdminStoreSettingsResponse)
def admin_get_settings(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Return persistent store order and payment settings."""
    row = get_store_settings(db)
    return build_admin_settings_payload(row)


@router.put("", response_model=AdminStoreSettingsResponse)
def admin_update_settings(
    payload: AdminStoreSettingsUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Update persistent store order and/or payment settings in PostgreSQL."""
    row = update_store_settings(
        db,
        minimum_order_amount=payload.minimum_order_amount,
        online_payment_enabled=payload.online_payment_enabled,
    )
    return build_admin_settings_payload(row)
