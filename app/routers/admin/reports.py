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
    brand_id: int | None = Query(default=None, gt=0),
    category_id: int | None = Query(default=None, gt=0),
    product_origin: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    data = get_sales_reports(
        db,
        days=days,
        brand_id=brand_id,
        category_id=category_id,
        product_origin=product_origin,
    )
    return {
        "product_revenue": str(data["product_revenue"]),
        "own_brand_revenue": str(data["own_brand_revenue"]),
        "third_party_revenue": str(data["third_party_revenue"]),
        "filtered_product_revenue": str(data["filtered_product_revenue"]),
        "total_shipping_charges": str(data["total_shipping_charges"]),
        "total_collected": str(data["total_collected"]),
        "total_revenue": str(data["total_revenue"]),
        "total_orders": data["total_orders"],
        "cancelled_orders": data["cancelled_orders"],
        "total_returns": data["total_returns"],
        "refunded_total": str(data["refunded_total"]),
        "total_warranty_claims": data["total_warranty_claims"],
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
        "product_sales": [
            {
                "product_id": p["product_id"],
                "product_name": p["product_name"],
                "product_origin": p["product_origin"],
                "brand_name": p["brand_name"],
                "category_name": p["category_name"],
                "units_sold": p["units_sold"],
                "revenue": str(p["revenue"]),
            }
            for p in data["product_sales"]
        ],
        "brand_sales": [
            {
                "brand_name": b["brand_name"],
                "units_sold": b["units_sold"],
                "revenue": str(b["revenue"]),
            }
            for b in data["brand_sales"]
        ],
        "category_sales": [
            {
                "category_name": c["category_name"],
                "units_sold": c["units_sold"],
                "revenue": str(c["revenue"]),
            }
            for c in data["category_sales"]
        ],
        "shop_sales": [
            {
                "shop_id": s["shop_id"],
                "shop_name": s["shop_name"],
                "category_name": s["category_name"],
                "owner_name": s["owner_name"],
                "approval_status": s["approval_status"],
                "is_active": s["is_active"],
                "product_count": s["product_count"],
                "orders_count": s["orders_count"],
                "units_sold": s["units_sold"],
                "revenue": str(s["revenue"]),
            }
            for s in data["shop_sales"]
        ],
        "active_shops": data["active_shops"],
        "pending_shopkeepers": data["pending_shopkeepers"],
        "approved_shopkeepers": data["approved_shopkeepers"],
        "customer_stats": data["customer_stats"],
    }
