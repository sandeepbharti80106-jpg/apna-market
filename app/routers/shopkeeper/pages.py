"""Shopkeeper Jinja2 HTML page routes (/shopkeeper/*) strictly isolated by vendor RBAC."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies.auth import get_current_customer_optional, get_current_shopkeeper_optional
from app.models.brand import Brand
from app.models.category import Category
from app.models.shopkeeper import Shopkeeper
from app.models.user import User
from app.services.return_service import list_shopkeeper_returns
from app.services.settings_service import is_shopkeeper_orders_enabled
from app.services.shopkeeper_service import (
    get_owned_product_or_error,
    get_shopkeeper_dashboard_metrics,
    get_shopkeeper_reports,
    list_shopkeeper_orders,
    list_shopkeeper_products,
    list_shopkeeper_shops,
)
from app.utils.helpers import format_inr
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    apply_no_store_headers,
    clear_shopkeeper_auth_cookies,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/shopkeeper", tags=["Shopkeeper Pages"])


def _render_shopkeeper_page(
    request: Request,
    template_name: str,
    ctx: dict,
    *,
    shopkeeper: Shopkeeper | None = None,
    status_code: int = 200,
) -> Response:
    response = templates.TemplateResponse(request, template_name, ctx, status_code=status_code)
    apply_no_store_headers(response)
    if shopkeeper is None and (
        request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ):
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
        )
        clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
    return response


def _redirect_shopkeeper(url: str, *, request: Request | None = None) -> RedirectResponse:
    response = RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)
    apply_no_store_headers(response)
    if request is not None and (
        request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ):
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
        )
        clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
    return response


def _require_shopkeeper_page(
    request: Request, shopkeeper: Shopkeeper | None
) -> Shopkeeper | RedirectResponse:
    if shopkeeper is not None:
        return shopkeeper
    if (
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(ADMIN_COOKIE_NAME)
    ) and not (
        request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only approved shopkeepers can access the Shopkeeper Portal.",
        )
    return _redirect_shopkeeper("/shopkeeper/login", request=request)


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
def shopkeeper_root(
    request: Request,
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    return _redirect_shopkeeper("/shopkeeper/dashboard")


@router.get("/login", response_class=HTMLResponse)
def shopkeeper_login_page(
    request: Request,
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
    customer: User | None = Depends(get_current_customer_optional),
):
    if shopkeeper:
        return _redirect_shopkeeper("/shopkeeper/dashboard")
    if customer:
        return _redirect_shopkeeper("/")
    return _render_shopkeeper_page(
        request,
        "shopkeeper/login.html",
        {"request": request, "auth_page_role": "guest"},
        shopkeeper=None,
    )


@router.get("/register", response_class=HTMLResponse)
def shopkeeper_register_page(
    request: Request,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
    customer: User | None = Depends(get_current_customer_optional),
):
    if shopkeeper:
        return _redirect_shopkeeper("/shopkeeper/dashboard")
    if customer:
        return _redirect_shopkeeper("/")
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    return _render_shopkeeper_page(
        request,
        "shopkeeper/register.html",
        {"request": request, "categories": categories, "auth_page_role": "guest"},
        shopkeeper=None,
    )


@router.get("/verify-email", response_class=HTMLResponse)
def shopkeeper_verify_email_page(
    request: Request,
    email: str | None = Query(default=None),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
    customer: User | None = Depends(get_current_customer_optional),
):
    if shopkeeper:
        return _redirect_shopkeeper("/shopkeeper/dashboard")
    if customer:
        return _redirect_shopkeeper("/")
    return _render_shopkeeper_page(
        request,
        "shopkeeper/verify_email.html",
        {"request": request, "prefill_email": email or "", "auth_page_role": "guest"},
        shopkeeper=None,
    )


@router.get("/forgot-password", response_class=HTMLResponse)
def shopkeeper_forgot_password_page(
    request: Request,
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
    customer: User | None = Depends(get_current_customer_optional),
):
    if shopkeeper:
        return _redirect_shopkeeper("/shopkeeper/dashboard")
    if customer:
        return _redirect_shopkeeper("/")
    return _render_shopkeeper_page(
        request,
        "shopkeeper/forgot_password.html",
        {"request": request, "auth_page_role": "guest"},
        shopkeeper=None,
    )


@router.get("/dashboard", response_class=HTMLResponse)
def shopkeeper_dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    metrics = get_shopkeeper_dashboard_metrics(db, guard)
    shops, _ = list_shopkeeper_shops(db, guard)
    return _render_shopkeeper_page(
        request,
        "shopkeeper/dashboard.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "dashboard",
            "auth_page_role": "protected",
            "metrics": metrics,
            "shops": shops,
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "format_inr": format_inr,
        },
        shopkeeper=guard,
    )


@router.get("/shop", response_class=HTMLResponse)
def shopkeeper_shop_page(
    request: Request,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    shops, shop_counts = list_shopkeeper_shops(db, guard)
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    return _render_shopkeeper_page(
        request,
        "shopkeeper/shop.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "shop",
            "auth_page_role": "protected",
            "shops": shops,
            "shop_counts": shop_counts,
            "categories": categories,
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        },
        shopkeeper=guard,
    )


@router.get("/products", response_class=HTMLResponse)
def shopkeeper_products_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    shop_id: str | None = Query(default=None),
    stock_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    parsed_cat = int(category_id) if category_id and category_id.isdigit() else None
    parsed_shop = int(shop_id) if shop_id and shop_id.isdigit() else None

    shops, _ = list_shopkeeper_shops(db, guard)
    owned_ids = {s.id for s in shops}
    if parsed_shop is not None and parsed_shop not in owned_ids:
        parsed_shop = None

    products = list_shopkeeper_products(
        db,
        guard,
        q=q,
        category_id=parsed_cat,
        shop_id=parsed_shop,
        stock_status=stock_status,
    )
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    return _render_shopkeeper_page(
        request,
        "shopkeeper/products.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "products",
            "auth_page_role": "protected",
            "products": products,
            "shops": shops,
            "categories": categories,
            "q": q or "",
            "selected_category_id": parsed_cat,
            "selected_shop_id": parsed_shop,
            "selected_stock_status": stock_status or "",
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "format_inr": format_inr,
        },
        shopkeeper=guard,
    )


@router.get("/products/add", response_class=HTMLResponse)
def shopkeeper_add_product_page(
    request: Request,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    shops, _ = list_shopkeeper_shops(db, guard)
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    brands = (
        db.query(Brand)
        .filter(
            Brand.is_active.is_(True),
            Brand.is_deleted.is_(False),
            Brand.is_own_brand.is_(False),
        )
        .order_by(Brand.name.asc())
        .all()
    )
    return _render_shopkeeper_page(
        request,
        "shopkeeper/add_product.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "add_product",
            "auth_page_role": "protected",
            "shops": shops,
            "categories": categories,
            "brands": brands,
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        },
        shopkeeper=guard,
    )


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
def shopkeeper_edit_product_page(
    request: Request,
    product_id: int,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    product = get_owned_product_or_error(db, guard, product_id)
    shops, _ = list_shopkeeper_shops(db, guard)
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )
    brands = (
        db.query(Brand)
        .filter(
            Brand.is_active.is_(True),
            Brand.is_deleted.is_(False),
            Brand.is_own_brand.is_(False),
        )
        .order_by(Brand.name.asc())
        .all()
    )
    return _render_shopkeeper_page(
        request,
        "shopkeeper/edit_product.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "products",
            "auth_page_role": "protected",
            "product": product,
            "shops": shops,
            "categories": categories,
            "brands": brands,
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
        },
        shopkeeper=guard,
    )


@router.get("/orders", response_class=HTMLResponse)
def shopkeeper_orders_page(
    request: Request,
    order_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    orders_enabled = is_shopkeeper_orders_enabled(db)
    if not orders_enabled:
        return _render_shopkeeper_page(
            request,
            "shopkeeper/orders_disabled.html",
            {
                "request": request,
                "current_shopkeeper": guard,
                "active_page": "orders",
                "auth_page_role": "protected",
                "shopkeeper_orders_enabled": False,
            },
            shopkeeper=guard,
            status_code=status.HTTP_403_FORBIDDEN,
        )
    orders = list_shopkeeper_orders(db, guard, order_status=order_status)
    return _render_shopkeeper_page(
        request,
        "shopkeeper/orders.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "orders",
            "auth_page_role": "protected",
            "orders": orders,
            "selected_status": order_status or "",
            "shopkeeper_orders_enabled": True,
            "format_inr": format_inr,
        },
        shopkeeper=guard,
    )


@router.get("/returns", response_class=HTMLResponse)
def shopkeeper_returns_page(
    request: Request,
    return_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    returns = list_shopkeeper_returns(db, guard, status_filter=return_status)
    return _render_shopkeeper_page(
        request,
        "shopkeeper/returns.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "returns",
            "auth_page_role": "protected",
            "returns": returns,
            "selected_status": return_status or "",
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "format_inr": format_inr,
        },
        shopkeeper=guard,
    )


@router.get("/reports", response_class=HTMLResponse)
def shopkeeper_reports_page(
    request: Request,
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    guard = _require_shopkeeper_page(request, shopkeeper)
    if isinstance(guard, RedirectResponse):
        return guard
    report = get_shopkeeper_reports(db, guard, days=days)
    return _render_shopkeeper_page(
        request,
        "shopkeeper/reports.html",
        {
            "request": request,
            "current_shopkeeper": guard,
            "active_page": "reports",
            "auth_page_role": "protected",
            "report": report,
            "shopkeeper_orders_enabled": is_shopkeeper_orders_enabled(db),
            "format_inr": format_inr,
        },
        shopkeeper=guard,
    )
