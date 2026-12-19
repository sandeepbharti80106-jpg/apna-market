"""Admin dashboard KPIs and analytics API (/api/admin/dashboard)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.order import OrderResponse
from app.schemas.product import ProductResponse
from app.services.report_service import get_dashboard_metrics

router = APIRouter(prefix="/api/admin/dashboard", tags=["Admin Dashboard"])


@router.get("")
def admin_dashboard_summary(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    metrics = get_dashboard_metrics(db)
    return {
        "total_products": metrics["total_products"],
        "total_customers": metrics["total_customers"],
        "active_shops": metrics["active_shops"],
        "pending_shopkeepers": metrics["pending_shopkeepers"],
        "approved_shopkeepers": metrics["approved_shopkeepers"],
        "total_orders": metrics["total_orders"],
        "pending_orders": metrics["pending_orders"],
        "product_revenue": str(metrics["product_revenue"]),
        "total_shipping_charges": str(metrics["total_shipping_charges"]),
        "total_collected": str(metrics["total_collected"]),
        "total_revenue": str(metrics["total_revenue"]),
        "low_stock_count": metrics["low_stock_count"],
        "low_stock_products": [
            ProductResponse.model_validate(p).model_dump(mode="json")
            for p in metrics["low_stock_products"]
        ],
        "recent_orders": [
            OrderResponse.model_validate(o).model_dump(mode="json")
            for o in metrics["recent_orders"]
        ],
        "best_sellers": [
            {
                "product_id": b["product_id"],
                "product_name": b["product_name"],
                "units_sold": b["units_sold"],
                "revenue": str(b["revenue"]),
            }
            for b in metrics["best_sellers"]
        ],
    }
