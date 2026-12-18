"""Analytics, KPI dashboard, and sales reporting service."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User


def _revenue_order_filters() -> tuple:
    """Order scope used across dashboard and sales analytics (excludes cancelled/failed/refunded)."""
    return (
        Order.order_status != "cancelled",
        ~Order.payment_status.in_(["failed", "refunded", "cancelled"]),
    )


def get_dashboard_metrics(db: Session) -> dict:
    """Compute core admin dashboard KPIs, shipping revenue breakdown, best sellers, low stock, and recent orders."""
    total_products = (
        db.query(func.count(Product.id))
        .filter(Product.is_deleted.is_(False))
        .scalar()
        or 0
    )
    total_customers = (
        db.query(func.count(User.id))
        .filter(User.is_deleted.is_(False))
        .scalar()
        or 0
    )
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.order_status.in_(["pending", "confirmed", "processing"]))
        .scalar()
        or 0
    )

    product_revenue_raw, shipping_charges_raw = (
        db.query(
            func.coalesce(func.sum(Order.subtotal), Decimal("0.00")),
            func.coalesce(func.sum(Order.shipping_charge), Decimal("0.00")),
        )
        .filter(*_revenue_order_filters())
        .one()
    )
    product_revenue = Decimal(str(product_revenue_raw or "0.00")).quantize(Decimal("0.01"))
    total_shipping_charges = Decimal(str(shipping_charges_raw or "0.00")).quantize(Decimal("0.01"))
    total_collected = (product_revenue + total_shipping_charges).quantize(Decimal("0.01"))
    total_revenue = total_collected

    low_stock_products = (
        db.query(Product)
        .filter(
            Product.is_deleted.is_(False),
            Product.stock_quantity <= Product.low_stock_threshold,
        )
        .order_by(Product.stock_quantity.asc())
        .limit(10)
        .all()
    )

    recent_orders = (
        db.query(Order)
        .options(joinedload(Order.user))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(10)
        .all()
    )

    best_sellers_rows = (
        db.query(
            OrderItem.product_id,
            OrderItem.product_name,
            func.sum(OrderItem.quantity).label("units_sold"),
            func.sum(OrderItem.line_total).label("revenue"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(*_revenue_order_filters())
        .group_by(OrderItem.product_id, OrderItem.product_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(8)
        .all()
    )
    best_sellers = [
        {
            "product_id": row.product_id,
            "product_name": row.product_name,
            "units_sold": int(row.units_sold or 0),
            "revenue": Decimal(str(row.revenue or "0.00")).quantize(Decimal("0.01")),
        }
        for row in best_sellers_rows
    ]

    return {
        "total_products": total_products,
        "total_customers": total_customers,
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "product_revenue": product_revenue,
        "total_shipping_charges": total_shipping_charges,
        "total_collected": total_collected,
        "total_revenue": total_revenue,
        "low_stock_count": len(low_stock_products),
        "low_stock_products": low_stock_products,
        "recent_orders": recent_orders,
        "best_sellers": best_sellers,
    }


def get_sales_reports(db: Session, *, days: int = 30) -> dict:
    """Compute daily sales, monthly sales, top products, shipping revenue, and customer statistics."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    orders = (
        db.query(Order)
        .filter(Order.created_at >= cutoff, *_revenue_order_filters())
        .order_by(Order.created_at.asc())
        .all()
    )

    daily_map: dict[str, dict] = {}
    monthly_map: dict[str, dict] = {}
    for order in orders:
        created = order.created_at
        day_key = created.strftime("%Y-%m-%d")
        month_key = created.strftime("%Y-%m")
        sub = Decimal(str(order.subtotal or "0.00")).quantize(Decimal("0.01"))
        ship = Decimal(str(order.shipping_charge or "0.00")).quantize(Decimal("0.01"))
        collected = (sub + ship).quantize(Decimal("0.01"))

        if day_key not in daily_map:
            daily_map[day_key] = {
                "period": day_key,
                "orders": 0,
                "product_revenue": Decimal("0.00"),
                "shipping_charges": Decimal("0.00"),
                "revenue": Decimal("0.00"),
            }
        daily_map[day_key]["orders"] += 1
        daily_map[day_key]["product_revenue"] += sub
        daily_map[day_key]["shipping_charges"] += ship
        daily_map[day_key]["revenue"] += collected

        if month_key not in monthly_map:
            monthly_map[month_key] = {
                "period": month_key,
                "orders": 0,
                "product_revenue": Decimal("0.00"),
                "shipping_charges": Decimal("0.00"),
                "revenue": Decimal("0.00"),
            }
        monthly_map[month_key]["orders"] += 1
        monthly_map[month_key]["product_revenue"] += sub
        monthly_map[month_key]["shipping_charges"] += ship
        monthly_map[month_key]["revenue"] += collected

    total_orders = db.query(func.count(Order.id)).scalar() or 0
    cancelled_orders = (
        db.query(func.count(Order.id)).filter(Order.order_status == "cancelled").scalar() or 0
    )

    total_customers = (
        db.query(func.count(User.id)).filter(User.is_deleted.is_(False)).scalar() or 0
    )
    verified_customers = (
        db.query(func.count(User.id))
        .filter(User.is_deleted.is_(False), User.is_email_verified.is_(True))
        .scalar()
        or 0
    )
    active_customers = (
        db.query(func.count(User.id))
        .filter(User.is_deleted.is_(False), User.is_active.is_(True))
        .scalar()
        or 0
    )

    metrics = get_dashboard_metrics(db)

    return {
        "product_revenue": metrics["product_revenue"],
        "total_shipping_charges": metrics["total_shipping_charges"],
        "total_collected": metrics["total_collected"],
        "total_revenue": metrics["total_revenue"],
        "total_orders": total_orders,
        "cancelled_orders": cancelled_orders,
        "daily_sales": list(daily_map.values()),
        "monthly_sales": list(monthly_map.values()),
        "best_sellers": metrics["best_sellers"],
        "customer_stats": {
            "total_customers": total_customers,
            "verified_customers": verified_customers,
            "active_customers": active_customers,
        },
    }
