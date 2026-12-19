"""Shopkeeper sales & inventory analytics REST API (/api/shopkeeper/reports/*)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.product import ProductResponse
from app.services.shopkeeper_service import get_shopkeeper_reports

router = APIRouter(prefix="/api/shopkeeper/reports", tags=["Shopkeeper Reports"])


@router.get("/summary")
def shopkeeper_reports_summary(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper = Depends(require_shopkeeper),
) -> dict:
    data = get_shopkeeper_reports(db, shopkeeper, days=days)
    return {
        "days": data["days"],
        "shop_count": data["shop_count"],
        "total_products": data["total_products"],
        "active_products": data["active_products"],
        "out_of_stock_products": data["out_of_stock_products"],
        "total_orders": data["total_orders"],
        "total_product_sales": data["total_units_sold"],
        "total_revenue": str(data["total_sales"]),
        "daily_sales": [
            {
                "period": d["period"],
                "orders": d["orders"],
                "units_sold": d["units_sold"],
                "revenue": str(d["revenue"]),
            }
            for d in data["daily_sales"]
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
        "shop_breakdown": [
            {
                "shop_id": s["shop_id"],
                "shop_name": s["shop_name"],
                "orders": s["orders"],
                "units_sold": s["units_sold"],
                "revenue": str(s["revenue"]),
            }
            for s in data["shop_breakdown"]
        ],
        "low_stock_products": [
            ProductResponse.model_validate(p).model_dump(mode="json")
            for p in data["low_stock_items"]
        ],
        "out_of_stock_list": [
            ProductResponse.model_validate(p).model_dump(mode="json")
            for p in data["out_of_stock_list"]
        ],
    }
