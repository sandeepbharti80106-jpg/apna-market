"""Analytics, KPI dashboard, and sales reporting service."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.brand import Brand
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import ReturnRequest
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import User
from app.models.warranty import WarrantyClaim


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
        .filter(User.role == "customer", User.is_deleted.is_(False))
        .scalar()
        or 0
    )
    active_shops = (
        db.query(func.count(Shop.id))
        .filter(Shop.is_deleted.is_(False), Shop.is_active.is_(True), Shop.approval_status == "approved")
        .scalar()
        or 0
    )
    pending_shopkeepers = (
        db.query(func.count(Shopkeeper.id))
        .filter(Shopkeeper.is_deleted.is_(False), Shopkeeper.approval_status == "pending")
        .scalar()
        or 0
    )
    approved_shopkeepers = (
        db.query(func.count(Shopkeeper.id))
        .filter(Shopkeeper.is_deleted.is_(False), Shopkeeper.approval_status == "approved")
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

    origin_rows = (
        db.query(
            Product.product_origin,
            func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")).label("revenue"),
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units"),
        )
        .join(Product, OrderItem.product_id == Product.id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(OrderItem.item_status != "cancelled", *_revenue_order_filters())
        .group_by(Product.product_origin)
        .all()
    )
    own_brand_revenue = Decimal("0.00")
    third_party_revenue = Decimal("0.00")
    for orig, rev_raw, _ in origin_rows:
        amt = Decimal(str(rev_raw or "0.00")).quantize(Decimal("0.01"))
        if orig == "own_brand":
            own_brand_revenue += amt
        else:
            third_party_revenue += amt

    open_returns_count = (
        db.query(func.count(ReturnRequest.id))
        .filter(~ReturnRequest.status.in_(["closed", "rejected", "refunded"]))
        .scalar()
        or 0
    )
    open_warranty_claims_count = (
        db.query(func.count(WarrantyClaim.id))
        .filter(~WarrantyClaim.status.in_(["closed", "rejected", "repaired"]))
        .scalar()
        or 0
    )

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
        "active_shops": active_shops,
        "pending_shopkeepers": pending_shopkeepers,
        "approved_shopkeepers": approved_shopkeepers,
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "product_revenue": product_revenue,
        "own_brand_revenue": own_brand_revenue,
        "third_party_revenue": third_party_revenue,
        "total_shipping_charges": total_shipping_charges,
        "total_collected": total_collected,
        "total_revenue": total_revenue,
        "open_returns_count": open_returns_count,
        "open_warranty_claims_count": open_warranty_claims_count,
        "low_stock_count": len(low_stock_products),
        "low_stock_products": low_stock_products,
        "recent_orders": recent_orders,
        "best_sellers": best_sellers,
    }


def get_shop_wise_sales_report(db: Session) -> list[dict]:
    """Aggregate shop-wise product counts, orders, units sold, and revenue across the marketplace."""
    shops = (
        db.query(Shop)
        .options(
            joinedload(Shop.category),
            joinedload(Shop.shopkeeper).joinedload(Shopkeeper.user),
        )
        .filter(Shop.is_deleted.is_(False))
        .order_by(Shop.id.asc())
        .all()
    )

    product_counts = dict(
        db.query(Product.shop_id, func.count(Product.id))
        .filter(Product.shop_id.is_not(None), Product.is_deleted.is_(False))
        .group_by(Product.shop_id)
        .all()
    )

    sales_rows = (
        db.query(
            OrderItem.shop_id,
            func.count(func.distinct(OrderItem.order_id)).label("orders_count"),
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")).label("revenue"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(
            OrderItem.shop_id.is_not(None),
            OrderItem.item_status != "cancelled",
            *_revenue_order_filters(),
        )
        .group_by(OrderItem.shop_id)
        .all()
    )
    sales_by_shop = {int(r.shop_id): r for r in sales_rows if r.shop_id is not None}

    rows: list[dict] = []
    for s in shops:
        agg = sales_by_shop.get(s.id)
        owner_name = (
            s.shopkeeper.user.full_name
            if s.shopkeeper and s.shopkeeper.user and not s.shopkeeper.is_deleted
            else "Platform / House Store"
        )
        rows.append(
            {
                "shop_id": s.id,
                "shop_name": s.name,
                "category_name": s.category.name if s.category else "-",
                "owner_name": owner_name,
                "shopkeeper_id": s.shopkeeper_id,
                "approval_status": s.approval_status,
                "is_active": bool(s.is_active),
                "product_count": int(product_counts.get(s.id, 0)),
                "orders_count": int(agg.orders_count or 0) if agg else 0,
                "units_sold": int(agg.units_sold or 0) if agg else 0,
                "revenue": Decimal(str(agg.revenue or "0.00")).quantize(Decimal("0.01"))
                if agg
                else Decimal("0.00"),
            }
        )
    return sorted(rows, key=lambda r: (r["revenue"], r["product_count"]), reverse=True)


def get_sales_reports(
    db: Session,
    *,
    days: int = 30,
    brand_id: int | None = None,
    category_id: int | None = None,
    product_origin: str | None = None,
) -> dict:
    """Compute daily sales, monthly sales, top products, brand/category breakdown, shipping revenue & returns/warranty stats."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    orders_q = db.query(Order).filter(Order.created_at >= cutoff, *_revenue_order_filters())
    orders = orders_q.order_by(Order.created_at.asc()).all()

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
        db.query(func.count(User.id))
        .filter(User.role == "customer", User.is_deleted.is_(False))
        .scalar()
        or 0
    )
    verified_customers = (
        db.query(func.count(User.id))
        .filter(User.role == "customer", User.is_deleted.is_(False), User.is_email_verified.is_(True))
        .scalar()
        or 0
    )
    active_customers = (
        db.query(func.count(User.id))
        .filter(User.role == "customer", User.is_deleted.is_(False), User.is_active.is_(True))
        .scalar()
        or 0
    )

    metrics = get_dashboard_metrics(db)
    shop_sales = get_shop_wise_sales_report(db)

    filtered_items_q = (
        db.query(
            Product.id,
            Product.name,
            Product.product_origin,
            Brand.name.label("brand_name"),
            Category.name.label("category_name"),
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")).label("revenue"),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .outerjoin(Brand, Product.brand_id == Brand.id)
        .filter(
            Order.created_at >= cutoff,
            OrderItem.item_status != "cancelled",
            *_revenue_order_filters(),
        )
    )
    if brand_id is not None:
        filtered_items_q = filtered_items_q.filter(Product.brand_id == brand_id)
    if category_id is not None:
        filtered_items_q = filtered_items_q.filter(Product.category_id == category_id)
    if product_origin in {"own_brand", "third_party"}:
        filtered_items_q = filtered_items_q.filter(Product.product_origin == product_origin)

    product_sales_rows = (
        filtered_items_q.group_by(Product.id, Product.name, Product.product_origin, Brand.name, Category.name)
        .order_by(func.sum(OrderItem.line_total).desc())
        .all()
    )
    product_sales = [
        {
            "product_id": r.id,
            "product_name": r.name,
            "product_origin": r.product_origin,
            "brand_name": r.brand_name or ("Apna Market" if r.product_origin == "own_brand" else "-"),
            "category_name": r.category_name,
            "units_sold": int(r.units_sold or 0),
            "revenue": Decimal(str(r.revenue or "0.00")).quantize(Decimal("0.01")),
        }
        for r in product_sales_rows
    ]

    brand_sales_map: dict[str, dict] = {}
    category_sales_map: dict[str, dict] = {}
    filtered_product_revenue = Decimal("0.00")
    for ps in product_sales:
        filtered_product_revenue += ps["revenue"]
        b_key = ps["brand_name"]
        if b_key not in brand_sales_map:
            brand_sales_map[b_key] = {"brand_name": b_key, "units_sold": 0, "revenue": Decimal("0.00")}
        brand_sales_map[b_key]["units_sold"] += ps["units_sold"]
        brand_sales_map[b_key]["revenue"] += ps["revenue"]

        c_key = ps["category_name"]
        if c_key not in category_sales_map:
            category_sales_map[c_key] = {"category_name": c_key, "units_sold": 0, "revenue": Decimal("0.00")}
        category_sales_map[c_key]["units_sold"] += ps["units_sold"]
        category_sales_map[c_key]["revenue"] += ps["revenue"]

    total_returns = db.query(func.count(ReturnRequest.id)).scalar() or 0
    refunded_total_raw = (
        db.query(func.coalesce(func.sum(ReturnRequest.refund_amount), Decimal("0.00")))
        .filter(ReturnRequest.refund_status == "completed")
        .scalar()
    )
    refunded_total = Decimal(str(refunded_total_raw or "0.00")).quantize(Decimal("0.01"))
    total_warranty_claims = db.query(func.count(WarrantyClaim.id)).scalar() or 0

    return {
        "product_revenue": metrics["product_revenue"],
        "own_brand_revenue": metrics["own_brand_revenue"],
        "third_party_revenue": metrics["third_party_revenue"],
        "filtered_product_revenue": filtered_product_revenue.quantize(Decimal("0.01")),
        "total_shipping_charges": metrics["total_shipping_charges"],
        "total_collected": metrics["total_collected"],
        "total_revenue": metrics["total_revenue"],
        "total_orders": total_orders,
        "cancelled_orders": cancelled_orders,
        "total_returns": total_returns,
        "refunded_total": refunded_total,
        "total_warranty_claims": total_warranty_claims,
        "daily_sales": list(daily_map.values()),
        "monthly_sales": list(monthly_map.values()),
        "best_sellers": metrics["best_sellers"],
        "product_sales": product_sales,
        "brand_sales": sorted(brand_sales_map.values(), key=lambda x: x["revenue"], reverse=True),
        "category_sales": sorted(category_sales_map.values(), key=lambda x: x["revenue"], reverse=True),
        "shop_sales": shop_sales,
        "active_shops": metrics["active_shops"],
        "pending_shopkeepers": metrics["pending_shopkeepers"],
        "approved_shopkeepers": metrics["approved_shopkeepers"],
        "customer_stats": {
            "total_customers": total_customers,
            "verified_customers": verified_customers,
            "active_customers": active_customers,
        },
    }
