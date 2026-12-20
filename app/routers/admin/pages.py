"""Admin Jinja2 HTML page routes (/admin/*) strictly protected from customer access."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.dependencies.auth import get_current_admin_optional
from app.models.banner import Banner
from app.models.category import Category
from app.models.order import Order
from app.models.product import Product
from app.models.shop import Shop
from app.models.user import AdminUser, User
from app.services.report_service import get_dashboard_metrics, get_sales_reports
from app.services.return_service import list_admin_returns
from app.services.settings_service import build_admin_settings_payload, get_store_settings
from app.services.shop_service import admin_list_shops
from app.services.shopkeeper_service import admin_list_shopkeepers
from app.services.support_service import admin_list_support_tickets
from app.utils.helpers import format_inr
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    apply_no_store_headers,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/admin", tags=["Admin Pages"])


def _require_admin_page(request: Request, admin: AdminUser | None) -> AdminUser | RedirectResponse:
    if admin is not None:
        return admin
    if (
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ) and not (
        request.cookies.get(ADMIN_COOKIE_NAME)
        or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators are permitted to access the Admin Dashboard.",
        )
    return apply_no_store_headers(
        RedirectResponse(url="/admin/login", status_code=status.HTTP_302_FOUND)
    )


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
def admin_root(
    request: Request,
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    return apply_no_store_headers(
        RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_302_FOUND)
    )


@router.get("/login", response_class=HTMLResponse)
def admin_login_page(
    request: Request,
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    if admin:
        return apply_no_store_headers(
            RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_302_FOUND)
        )
    return apply_no_store_headers(
        templates.TemplateResponse(request, "admin/login.html", {"request": request})
    )


@router.get("/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(
    request: Request,
    reset_success: str | None = Query(default=None),
    orders_cleared: int | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    metrics = get_dashboard_metrics(db)
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "dashboard",
            "metrics": metrics,
            "reset_success": reset_success == "1",
            "orders_cleared": orders_cleared or 0,
            "format_inr": format_inr,
        },
    )


@router.get("/products", response_class=HTMLResponse)
def admin_products_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    shop_id: str | None = Query(default=None),
    low_stock: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard

    parsed_cat = int(category_id) if category_id and category_id.isdigit() else None
    parsed_shop = int(shop_id) if shop_id and shop_id.isdigit() else None
    is_low = low_stock == "1"

    query = (
        db.query(Product)
        .options(joinedload(Product.images), joinedload(Product.category), joinedload(Product.shop))
        .filter(Product.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(term), Product.sku.ilike(term)))
    if parsed_cat:
        query = query.filter(Product.category_id == parsed_cat)
    if parsed_shop:
        query = query.filter(Product.shop_id == parsed_shop)
    if is_low:
        query = query.filter(Product.stock_quantity <= Product.low_stock_threshold)

    products = query.order_by(Product.id.desc()).all()
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
        .all()
    )
    shops = (
        db.query(Shop)
        .options(joinedload(Shop.category))
        .filter(Shop.is_deleted.is_(False))
        .order_by(Shop.name.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/products.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "products",
            "products": products,
            "categories": categories,
            "shops": shops,
            "q": q,
            "selected_category_id": parsed_cat,
            "selected_shop_id": parsed_shop,
            "low_stock": is_low,
            "format_inr": format_inr,
        },
    )


@router.get("/products/add", response_class=HTMLResponse)
def admin_add_product_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
        .all()
    )
    shops = (
        db.query(Shop)
        .options(joinedload(Shop.category))
        .filter(Shop.is_deleted.is_(False))
        .order_by(Shop.name.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/add_product.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "add_product",
            "categories": categories,
            "shops": shops,
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        },
    )


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
def admin_edit_product_page(
    request: Request,
    product_id: int,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    product = (
        db.query(Product)
        .options(joinedload(Product.images), joinedload(Product.shop))
        .filter(Product.id == product_id, Product.is_deleted.is_(False))
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
        .all()
    )
    shops = (
        db.query(Shop)
        .options(joinedload(Shop.category))
        .filter(Shop.is_deleted.is_(False))
        .order_by(Shop.name.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/edit_product.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "products",
            "product": product,
            "categories": categories,
            "shops": shops,
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        },
    )


@router.get("/categories", response_class=HTMLResponse)
def admin_categories_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/categories.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "categories",
            "categories": categories,
        },
    )


@router.get("/shops", response_class=HTMLResponse)
def admin_shops_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    parsed_cat = int(category_id) if category_id and category_id.isdigit() else None
    shops, shop_counts = admin_list_shops(
        db,
        q=q,
        category_id=parsed_cat,
        status_filter=status_filter,
    )
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/shops.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "shops",
            "shops": shops,
            "shop_counts": shop_counts,
            "categories": categories,
            "q": q,
            "selected_category_id": parsed_cat,
            "selected_status": status_filter or "",
        },
    )


@router.get("/orders", response_class=HTMLResponse)
def admin_orders_page(
    request: Request,
    order_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    query = db.query(Order).options(joinedload(Order.items), joinedload(Order.payments))
    if order_status:
        query = query.filter(Order.order_status == order_status)
    orders = query.order_by(Order.created_at.desc(), Order.id.desc()).all()
    return templates.TemplateResponse(
        request,
        "admin/orders.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "orders",
            "orders": orders,
            "selected_status": order_status,
            "format_inr": format_inr,
        },
    )


@router.get("/customers", response_class=HTMLResponse)
def admin_customers_page(
    request: Request,
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    query = (
        db.query(User)
        .options(joinedload(User.orders))
        .filter(User.role == "customer", User.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(User.full_name.ilike(term), User.email.ilike(term), User.mobile_number.ilike(term))
        )
    customers = query.order_by(User.created_at.desc()).all()
    return templates.TemplateResponse(
        request,
        "admin/customers.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "customers",
            "customers": customers,
            "q": q,
        },
    )


@router.get("/banners", response_class=HTMLResponse)
def admin_banners_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    banners = (
        db.query(Banner)
        .filter(Banner.is_deleted.is_(False))
        .order_by(Banner.display_order.asc(), Banner.id.desc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/banners.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "banners",
            "banners": banners,
        },
    )


@router.get("/reports", response_class=HTMLResponse)
def admin_reports_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    report = get_sales_reports(db, days=30)
    return templates.TemplateResponse(
        request,
        "admin/reports.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "reports",
            "report": report,
            "format_inr": format_inr,
        },
    )


@router.get("/shopkeepers", response_class=HTMLResponse)
def admin_shopkeepers_page(
    request: Request,
    q: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    shopkeepers = admin_list_shopkeepers(
        db,
        q=q,
        approval_status=approval_status,
    )
    return templates.TemplateResponse(
        request,
        "admin/shopkeepers.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "shopkeepers",
            "shopkeepers": shopkeepers,
            "q": q or "",
            "selected_status": approval_status or "",
            "format_inr": format_inr,
        },
    )


@router.get("/settings", response_class=HTMLResponse)
def admin_settings_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    row = get_store_settings(db)
    store_settings = build_admin_settings_payload(row)
    return templates.TemplateResponse(
        request,
        "admin/settings.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "settings",
            "store_settings": store_settings,
            "format_inr": format_inr,
        },
    )


@router.get("/support", response_class=HTMLResponse)
def admin_support_page(
    request: Request,
    ticket_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    tickets = admin_list_support_tickets(db, status_filter=ticket_status)
    return templates.TemplateResponse(
        request,
        "admin/support.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "support",
            "tickets": tickets,
            "selected_status": ticket_status or "",
        },
    )


@router.get("/returns", response_class=HTMLResponse)
def admin_returns_page(
    request: Request,
    q: str | None = Query(default=None),
    return_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    returns = list_admin_returns(db, q=q, status_filter=return_status)
    return templates.TemplateResponse(
        request,
        "admin/returns.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "returns",
            "returns": returns,
            "q": q or "",
            "selected_status": return_status or "",
            "format_inr": format_inr,
        },
    )
