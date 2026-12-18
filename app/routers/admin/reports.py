"""Admin analytics and sales reports API (/api/admin/reports/*)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.services.report_service import get_sales_reports

router = APIRouter(prefix="/api/admin/reports", tags=["Admin Reports"])


@router.get("/summary")
def admin_reports_summary(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    data = get_sales_reports(db, days=days)
    return {
        "product_revenue": str(data["product_revenue"]),
        "total_shipping_charges": str(data["total_shipping_charges"]),
        "total_collected": str(data["total_collected"]),
        "total_revenue": str(data["total_revenue"]),
        "total_orders": data["total_orders"],
        "cancelled_orders": data["cancelled_orders"],
        "daily_sales": [
            {
                "period": d["period"],
                "orders": d["orders"],
                "product_revenue": str(d["product_revenue"]),
                "shipping_charges": str(d["shipping_charges"]),
                "revenue": str(d["revenue"]),
            }
            for d in data["daily_sales"]
        ],
        "monthly_sales": [
            {
                "period": m["period"],
                "orders": m["orders"],
                "product_revenue": str(m["product_revenue"]),
                "shipping_charges": str(m["shipping_charges"]),
                "revenue": str(m["revenue"]),
            }
            for m in data["monthly_sales"]
        ],
        "best_sellers": [
            {
                "product_id": b["product_id"],
                "product_name": b["product_name"],
                "units_sold": b["units_sold"],
                "revenue": str(b["revenue"]),
            }
            for b in data["best_sellers"]
        ],
        "customer_stats": data["customer_stats"],
    }
