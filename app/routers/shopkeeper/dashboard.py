"""Shopkeeper dashboard KPI API (/api/shopkeeper/dashboard)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.product import ProductResponse
from app.services.shopkeeper_service import get_shopkeeper_dashboard_metrics

router = APIRouter(prefix="/api/shopkeeper/dashboard", tags=["Shopkeeper Dashboard"])


@router.get("")
def shopkeeper_dashboard_summary(
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    metrics = get_shopkeeper_dashboard_metrics(db, shopkeeper)
    return {
        "shop_count": metrics["shop_count"],
        "total_products": metrics["total_products"],
        "active_products": metrics["active_products"],
        "out_of_stock_products": metrics["out_of_stock_products"],
        "low_stock_products_count": metrics["low_stock_products_count"],
        "total_orders": metrics["total_orders"],
        "total_units_sold": metrics["total_units_sold"],
        "total_sales": str(metrics["total_sales"]),
        "low_stock_items": [
            ProductResponse.model_validate(p).model_dump(mode="json")
            for p in metrics["low_stock_items"]
        ],
        "recent_orders": [
            {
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
            for o in metrics["recent_orders"]
        ],
    }
