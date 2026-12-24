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
from app.models.ai_catalog import AIInteractionLog
from app.models.banner import Banner
from app.models.category import Category
from app.models.order import Order
from app.models.product import Product
from app.models.user import AdminUser, User
from app.models.warranty import WARRANTY_CLAIM_STATUSES
from app.services.knowledge_base_service import admin_list_faqs
from app.services.launch_service import list_admin_launches
from app.services.report_service import get_dashboard_metrics, get_sales_reports
from app.services.return_service import list_admin_returns
from app.services.settings_service import build_admin_settings_payload, get_store_settings
from app.services.support_service import admin_list_support_tickets
from app.services.warranty_service import (
    admin_list_registrations,
    admin_list_warranty_claims,
)
from app.utils.helpers import format_inr
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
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
    low_stock: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard

    parsed_cat = int(category_id) if category_id and category_id.isdigit() else None
    is_low = low_stock == "1"

    query = (
        db.query(Product)
        .options(
            joinedload(Product.images),
            joinedload(Product.category),
            joinedload(Product.specifications),
        )
        .filter(Product.is_deleted.is_(False))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(term), Product.sku.ilike(term)))
    if parsed_cat:
        query = query.filter(Product.category_id == parsed_cat)
    if is_low:
        query = query.filter(Product.stock_quantity <= Product.low_stock_threshold)

    products = query.order_by(Product.id.desc()).all()
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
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
            "q": q,
            "selected_category_id": parsed_cat,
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
    return templates.TemplateResponse(
        request,
        "admin/add_product.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "add_product",
            "categories": categories,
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
        .options(
            joinedload(Product.images),
            joinedload(Product.specifications),
        )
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
    return templates.TemplateResponse(
        request,
        "admin/edit_product.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "products",
            "product": product,
            "categories": categories,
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
    days: int = Query(default=30, ge=1, le=365),
    category_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    parsed_cat = int(category_id) if category_id and category_id.isdigit() else None
    report = get_sales_reports(
        db,
        days=days,
        category_id=parsed_cat,
    )
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/reports.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "reports",
            "report": report,
            "categories": categories,
            "days": days,
            "selected_category_id": parsed_cat,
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
    ai_logs = (
        db.query(AIInteractionLog)
        .order_by(AIInteractionLog.created_at.desc(), AIInteractionLog.id.desc())
        .limit(25)
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/settings.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "settings",
            "store_settings": store_settings,
            "ai_logs": ai_logs,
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


@router.get("/launches", response_class=HTMLResponse)
def admin_launches_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    launches, launch_counts = list_admin_launches(db)
    categories = (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/launches.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "launches",
            "launches": launches,
            "launch_counts": launch_counts,
            "categories": categories,
            "format_inr": format_inr,
        },
    )


@router.get("/warranties", response_class=HTMLResponse)
def admin_warranties_page(
    request: Request,
    claim_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    registrations = admin_list_registrations(db)
    claims = admin_list_warranty_claims(db, status_filter=claim_status)
    return templates.TemplateResponse(
        request,
        "admin/warranties.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "warranties",
            "registrations": registrations,
            "claims": claims,
            "claim_statuses": WARRANTY_CLAIM_STATUSES,
            "selected_claim_status": claim_status or "",
        },
    )


@router.get("/knowledge-base", response_class=HTMLResponse)
def admin_knowledge_base_page(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    guard = _require_admin_page(request, admin)
    if isinstance(guard, RedirectResponse):
        return guard
    faqs = admin_list_faqs(db)
    products = (
        db.query(Product)
        .filter(Product.is_deleted.is_(False))
        .order_by(Product.name.asc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/knowledge_base.html",
        {
            "request": request,
            "current_admin": guard,
            "active_page": "knowledge_base",
            "faqs": faqs,
            "products": products,
        },
    )
