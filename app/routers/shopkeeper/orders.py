"""Shopkeeper scoped order fulfillment REST API (/api/shopkeeper/orders/*)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.shopkeeper import ShopkeeperOrderStatusUpdateRequest
from app.services.settings_service import is_shopkeeper_orders_enabled
from app.services.shopkeeper_service import (
    _serialize_vendor_order,
    get_shopkeeper_order_detail,
    list_shopkeeper_orders,
    send_shopkeeper_delivery_otp,
    update_shopkeeper_order_status,
)

router = APIRouter(prefix="/api/shopkeeper/orders", tags=["Shopkeeper Orders"])


def _require_shopkeeper_orders_enabled(db: Session = Depends(get_db)) -> None:
    if not is_shopkeeper_orders_enabled(db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Shop Orders functionality is currently disabled by Admin.",
        )


def _json_vendor_order(o: dict) -> dict:
    return {
        **o,
        "created_at": o["created_at"].isoformat(),
        "vendor_subtotal": str(o["vendor_subtotal"]),
        "items": [
            {
                **it,
                "unit_price": str(it["unit_price"]),
                "line_total": str(it["line_total"]),
            }
            for it in o["items"]
        ],
    }


@router.get("")
def list_my_orders(
    order_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
    _: None = Depends(_require_shopkeeper_orders_enabled),
) -> list[dict]:
    orders = list_shopkeeper_orders(db, shopkeeper, order_status=order_status)
    return [_json_vendor_order(o) for o in orders]


@router.get("/{order_id}")
def get_my_order_detail(
    order_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
    _: None = Depends(_require_shopkeeper_orders_enabled),
) -> dict:
    order, vendor_items = get_shopkeeper_order_detail(db, shopkeeper, order_id)
    return _json_vendor_order(_serialize_vendor_order(order, vendor_items))


@router.post("/{order_id}/send-delivery-otp")
def shopkeeper_send_delivery_otp(
    order_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
    _: None = Depends(_require_shopkeeper_orders_enabled),
) -> dict:
    return send_shopkeeper_delivery_otp(db, shopkeeper, order_id)


@router.patch("/{order_id}/status")
def shopkeeper_update_order_status(
    order_id: int,
    payload: ShopkeeperOrderStatusUpdateRequest,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
    _: None = Depends(_require_shopkeeper_orders_enabled),
) -> dict:
    updated = update_shopkeeper_order_status(
        db,
        shopkeeper,
        order_id,
        new_status=payload.order_status,
        reason=payload.reason,
        delivery_otp=payload.delivery_otp,
    )
    return _json_vendor_order(updated)
