"""Customer Jinja2 HTML page routes."""

from decimal import Decimal
import math
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.dependencies.auth import (
    get_current_admin_optional,
    get_current_customer_optional,
    get_current_shopkeeper_optional,
)
from app.models.cart import Cart, CartItem
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.shopkeeper import Shopkeeper
from app.models.user import Address, AdminUser, User
from app.models.wishlist import Wishlist
from app.services.product_service import (
    get_active_banners,
    get_active_categories,
    get_homepage_category_sections,
    get_product_detail,
    get_related_products,
    search_products,
)
from app.services.return_service import build_customer_item_return_eligibility
from app.services.settings_service import get_store_settings
from app.services.shop_service import (
    _active_product_counts_by_shop,
    get_active_shop_by_ref,
    get_active_shops,
    get_shop_products,
)
from app.services.support_service import list_customer_tickets
from app.utils.helpers import format_inr, get_category_visual
from app.utils.i18n import (
    LANG_COOKIE_NAME,
    SUPPORTED_LANGUAGES,
    build_client_i18n_bundle,
    get_request_language,
    translate,
    translate_banner,
    translate_category,
    translate_product_desc,
    translate_product_name,
    translate_product_short_desc,
)
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    apply_no_store_headers,
    clear_customer_auth_cookies,
    decrypt_delivery_otp,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["Customer Pages"])


def _base_context(
    request: Request,
    db: Session,
    customer: User | None,
    *,
    active_nav: str = "",
    active_category_id: int | None = None,
    search_query: str | None = None,
    auth_page_role: str = "public",
) -> dict:
    nav_categories = get_active_categories(db)
    cart_count = 0
    wishlist_count = 0
    wishlist_product_ids: set[int] = set()

    if customer:
        cart = (
            db.query(Cart)
            .options(joinedload(Cart.items))
            .filter(Cart.user_id == customer.id)
            .first()
        )
        if cart:
            cart_count = sum(item.quantity for item in cart.items)

        wishlist = (
            db.query(Wishlist)
            .options(joinedload(Wishlist.items))
            .filter(Wishlist.user_id == customer.id)
            .first()
        )
        if wishlist:
            wishlist_product_ids = {item.product_id for item in wishlist.items}
            wishlist_count = len(wishlist_product_ids)

    lang = get_request_language(request)
    return {
        "request": request,
        "current_customer": customer,
        "is_customer_authenticated": bool(customer),
        "auth_page_role": auth_page_role,
        "nav_categories": nav_categories,
        "cart_count": cart_count,
        "wishlist_count": wishlist_count,
        "wishlist_product_ids": wishlist_product_ids,
        "active_nav": active_nav,
        "active_category_id": active_category_id,
        "search_query": search_query,
        "format_inr": format_inr,
        "get_category_visual": get_category_visual,
        "current_lang": lang,
        "t": lambda key, **kw: translate(key, lang, **kw),
        "tc": lambda text: translate_category(text, lang),
        "tb": lambda text: translate_banner(text, lang),
        "tp": lambda text: translate_product_name(text, lang),
        "tps": lambda short_desc, prod_name=None: translate_product_short_desc(
            short_desc, prod_name, lang
        ),
        "tpd": lambda desc, prod_name=None, cat_name=None: translate_product_desc(
            desc, prod_name, cat_name, lang
        ),
        "ui_i18n": build_client_i18n_bundle(lang),
    }


class _LanguageRequest(BaseModel):
    language: str


@router.post("/api/language")
def set_customer_language(payload: _LanguageRequest, response: Response) -> dict:
    """Persist selected customer UI language preference in an HTTP cookie."""
    lang = (payload.language or "").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported language selection.",
        )
    response.set_cookie(
        key=LANG_COOKIE_NAME,
        value=lang,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=365 * 86400,
        path="/",
    )
    return {"language": lang}


def _clear_invalid_customer_cookie_if_needed(
    request: Request, response: Response, customer: User | None
) -> None:
    """Clear an invalid/expired customer cookie without disturbing active admin/shopkeeper sessions."""
    if customer is None and (
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    ):
        has_other_cookie = bool(
            request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
        )
        clear_customer_auth_cookies(response, include_csrf=not has_other_cookie)


def _render_customer_page(
    request: Request,
    template_name: str,
    ctx: dict,
    *,
    customer: User | None = None,
) -> Response:
    response = templates.TemplateResponse(request, template_name, ctx)
    apply_no_store_headers(response)
    _clear_invalid_customer_cookie_if_needed(request, response, customer)
    return response


def _redirect_customer(
    url: str,
    *,
    request: Request | None = None,
    customer: User | None = None,
) -> RedirectResponse:
    response = RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)
    apply_no_store_headers(response)
    if request is not None:
        _clear_invalid_customer_cookie_if_needed(request, response, customer)
    return response


def _login_redirect(path: str, request: Request | None = None) -> RedirectResponse:
    return _redirect_customer(f"/login?next={quote(path)}", request=request, customer=None)


@router.get("/", response_class=HTMLResponse)
def customer_home_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
    admin: AdminUser | None = Depends(get_current_admin_optional),
):
    if not customer:
        if shopkeeper:
            return _redirect_customer("/shopkeeper/dashboard", request=request, customer=None)
        if admin:
            return _redirect_customer("/admin/dashboard", request=request, customer=None)
        return _redirect_customer("/login", request=request, customer=None)

    banners = get_active_banners(db)
    shops, shop_counts, shop_total = get_active_shops(db, page=1, page_size=2)
    sections = get_homepage_category_sections(db, per_category_limit=12)
    ctx = _base_context(request, db, customer, active_nav="home")
    ctx.update(
        {
            "banners": banners,
            "shops": shops,
            "shop_counts": shop_counts,
            "shop_total": shop_total,
            "category_sections": sections,
        }
    )
    return _render_customer_page(request, "customer/home.html", ctx, customer=customer)


@router.get("/search", response_class=HTMLResponse)
def customer_search_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    shop_id: str | None = Query(default=None),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    in_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not q or not q.strip():
        return _redirect_customer("/#shop-by-category", request=request, customer=customer)

    parsed_cat_id = int(category_id) if category_id and category_id.isdigit() else None
    parsed_shop_id = int(shop_id) if shop_id and shop_id.isdigit() else None
    parsed_min = Decimal(min_price) if min_price and min_price.strip() else None
    parsed_max = Decimal(max_price) if max_price and max_price.strip() else None
    page_size = 24

    products, total = search_products(
        db,
        q=q.strip(),
        category_id=parsed_cat_id,
        shop_id=parsed_shop_id,
        min_price=parsed_min,
        max_price=parsed_max,
        sort=sort,
        in_stock_only=in_stock_only,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size))
    filter_shops, _, _ = get_active_shops(db, category_id=parsed_cat_id, page_size=100)

    ctx = _base_context(
        request,
        db,
        customer,
        active_nav="search",
        active_category_id=parsed_cat_id,
        search_query=q.strip(),
    )
    ctx.update(
        {
            "page_title": f'{ctx["t"]("catalog.search_prefix")}: "{q.strip()}"',
            "raw_category_title": None,
            "form_action": "/search",
            "locked_category": False,
            "selected_category_id": parsed_cat_id,
            "selected_shop_id": parsed_shop_id,
            "filter_shops": filter_shops,
            "min_price": min_price or "",
            "max_price": max_price or "",
            "sort": sort,
            "in_stock_only": in_stock_only,
            "products": products,
            "total": total,
            "page": page,
            "total_pages": total_pages,
        }
    )
    return _render_customer_page(request, "customer/products.html", ctx, customer=customer)


@router.get("/categories/{category_id}", response_class=HTMLResponse)
def customer_category_page(
    request: Request,
    category_id: int,
    q: str | None = Query(default=None),
    shop_id: str | None = Query(default=None),
    shop_q: str | None = Query(default=None),
    shop_page: int = Query(default=1, ge=1),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    in_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.is_active.is_(True),
            Category.is_deleted.is_(False),
        )
        .first()
    )
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    shop_page_size = 12
    category_shops, shop_counts, shop_total = get_active_shops(
        db,
        category_id=category.id,
        q=shop_q,
        page=shop_page,
        page_size=shop_page_size,
    )
    all_cat_shops, _, _ = get_active_shops(db, category_id=category.id, page_size=100)
    shop_total_pages = max(1, math.ceil(shop_total / shop_page_size))

    parsed_shop_id = int(shop_id) if shop_id and shop_id.isdigit() else None
    parsed_min = Decimal(min_price) if min_price and min_price.strip() else None
    parsed_max = Decimal(max_price) if max_price and max_price.strip() else None
    page_size = 24
    products, total = search_products(
        db,
        q=q,
        category_id=category.id,
        shop_id=parsed_shop_id,
        min_price=parsed_min,
        max_price=parsed_max,
        sort=sort,
        in_stock_only=in_stock_only,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size))

    ctx = _base_context(
        request,
        db,
        customer,
        active_category_id=category.id,
        search_query=q,
    )
    ctx.update(
        {
            "category": category,
            "category_shops": category_shops,
            "filter_shops": all_cat_shops,
            "selected_shop_id": parsed_shop_id,
            "shop_counts": shop_counts,
            "shop_q": shop_q or "",
            "shop_page": shop_page,
            "shop_total": shop_total,
            "shop_total_pages": shop_total_pages,
            "page_title": ctx["tc"](category.name),
            "raw_category_title": category.name,
            "form_action": f"/categories/{category.id}",
            "locked_category": True,
            "selected_category_id": category.id,
            "min_price": min_price or "",
            "max_price": max_price or "",
            "sort": sort,
            "in_stock_only": in_stock_only,
            "products": products,
            "total": total,
            "page": page,
            "total_pages": total_pages,
        }
    )
    return _render_customer_page(request, "customer/products.html", ctx, customer=customer)


@router.get("/shops", response_class=HTMLResponse)
def customer_all_shops_page(
    request: Request,
    category_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    parsed_cat_id = int(category_id) if category_id and category_id.isdigit() else None
    page_size = 24
    shops, shop_counts, total = get_active_shops(
        db,
        category_id=parsed_cat_id,
        q=q,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size))
    categories = get_active_categories(db)
    ctx = _base_context(
        request,
        db,
        customer,
        active_nav="shops",
        active_category_id=parsed_cat_id,
    )
    ctx.update(
        {
            "shops": shops,
            "shop_counts": shop_counts,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "categories": categories,
            "selected_category_id": parsed_cat_id,
            "shop_q": (q or "").strip(),
        }
    )
    return _render_customer_page(request, "customer/shops.html", ctx, customer=customer)


@router.get("/shops/{shop_ref}", response_class=HTMLResponse)
@router.get("/shops/{shop_ref}/products", response_class=HTMLResponse)
def customer_shop_detail_page(
    request: Request,
    shop_ref: str,
    q: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    shop = get_active_shop_by_ref(db, shop_ref)
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    counts = _active_product_counts_by_shop(db, [shop.id])
    page_size = 24
    products, total = get_shop_products(
        db,
        shop_id=shop.id,
        q=q,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size))

    ctx = _base_context(
        request,
        db,
        customer,
        active_category_id=shop.category_id,
    )
    ctx.update(
        {
            "shop": shop,
            "shop_product_count": counts.get(shop.id, 0),
            "shop_search": q or "",
            "sort": sort,
            "products": products,
            "total": total,
            "page": page,
            "total_pages": total_pages,
        }
    )
    return _render_customer_page(request, "customer/shop_detail.html", ctx, customer=customer)


@router.get("/products/{product_id}", response_class=HTMLResponse)
def customer_product_detail_page(
    request: Request,
    product_id: int,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    product = get_product_detail(db, product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    related = get_related_products(db, product=product, limit=8)
    ctx = _base_context(request, db, customer, active_category_id=product.category_id)
    ctx.update({"product": product, "related_products": related})
    return _render_customer_page(request, "customer/product_detail.html", ctx, customer=customer)


@router.get("/login", response_class=HTMLResponse)
def customer_login_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    if customer:
        return _redirect_customer("/", request=request, customer=customer)
    if shopkeeper:
        return _redirect_customer("/shopkeeper/dashboard", request=request, customer=None)
    ctx = _base_context(request, db, None, auth_page_role="guest")
    return _render_customer_page(request, "customer/login.html", ctx, customer=None)


@router.get("/register", response_class=HTMLResponse)
def customer_register_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    if customer:
        return _redirect_customer("/", request=request, customer=customer)
    if shopkeeper:
        return _redirect_customer("/shopkeeper/dashboard", request=request, customer=None)
    ctx = _base_context(request, db, None, auth_page_role="guest")
    return _render_customer_page(request, "customer/register.html", ctx, customer=None)


@router.get("/verify-email", response_class=HTMLResponse)
def customer_verify_email_page(
    request: Request,
    email: str | None = Query(default=None),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    if customer and customer.is_email_verified:
        return _redirect_customer("/", request=request, customer=customer)
    if not customer and shopkeeper:
        return _redirect_customer("/shopkeeper/dashboard", request=request, customer=None)
    ctx = _base_context(
        request,
        db,
        customer,
        auth_page_role="verify_email" if customer else "guest",
    )
    ctx["prefill_email"] = email or (customer.email if customer else "")
    return _render_customer_page(request, "customer/verify_email.html", ctx, customer=customer)


@router.get("/forgot-password", response_class=HTMLResponse)
def customer_forgot_password_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
):
    if customer:
        return _redirect_customer("/", request=request, customer=customer)
    if shopkeeper:
        return _redirect_customer("/shopkeeper/dashboard", request=request, customer=None)
    ctx = _base_context(request, db, None, auth_page_role="guest")
    return _render_customer_page(request, "customer/forgot_password.html", ctx, customer=None)


@router.get("/cart", response_class=HTMLResponse)
def customer_cart_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/cart", request=request)
    from app.services.cart_service import build_cart_summary

    cart_summary = build_cart_summary(db, customer.id)
    store_settings = get_store_settings(db)
    ctx = _base_context(request, db, customer, auth_page_role="protected")
    ctx["cart_summary"] = cart_summary
    ctx["store_settings"] = store_settings
    return _render_customer_page(request, "customer/cart.html", ctx, customer=customer)


@router.get("/wishlist", response_class=HTMLResponse)
def customer_wishlist_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/wishlist", request=request)
    from app.services.wishlist_service import get_wishlist_summary

    wishlist_summary = get_wishlist_summary(db, customer.id)
    ctx = _base_context(request, db, customer, auth_page_role="protected")
    ctx["wishlist_items"] = wishlist_summary.items
    return _render_customer_page(request, "customer/wishlist.html", ctx, customer=customer)


@router.get("/checkout", response_class=HTMLResponse)
def customer_checkout_page(
    request: Request,
    buy_now: int | None = Query(default=None, gt=0),
    qty: int = Query(default=1, ge=1, le=50),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        target = f"/checkout?buy_now={buy_now}&qty={qty}" if buy_now else "/checkout"
        return _login_redirect(target, request=request)
    from app.services.cart_service import build_buy_now_summary, build_cart_summary

    if buy_now is not None:
        cart_summary = build_buy_now_summary(db, product_id=buy_now, quantity=qty)
    else:
        cart_summary = build_cart_summary(db, customer.id)
    addresses = (
        db.query(Address)
        .filter(Address.user_id == customer.id, Address.is_deleted.is_(False))
        .order_by(Address.is_default.desc(), Address.id.desc())
        .all()
    )
    store_settings = get_store_settings(db)
    ctx = _base_context(request, db, customer, auth_page_role="protected")
    ctx.update(
        {
            "cart_summary": cart_summary,
            "addresses": addresses,
            "buy_now_product_id": buy_now,
            "buy_now_quantity": qty if buy_now is not None else None,
            "online_payment_enabled": bool(store_settings.online_payment_enabled),
            "store_settings": store_settings,
        }
    )
    return _render_customer_page(request, "customer/checkout.html", ctx, customer=customer)


@router.get("/profile", response_class=HTMLResponse)
def customer_profile_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/profile", request=request)
    addresses = (
        db.query(Address)
        .filter(Address.user_id == customer.id, Address.is_deleted.is_(False))
        .order_by(Address.is_default.desc(), Address.id.desc())
        .all()
    )
    ctx = _base_context(request, db, customer, auth_page_role="protected")
    ctx["addresses"] = addresses
    return _render_customer_page(request, "customer/profile.html", ctx, customer=customer)


@router.get("/my-orders", response_class=HTMLResponse)
def customer_orders_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/my-orders", request=request)
    orders = (
        db.query(Order)
        .options(
            joinedload(Order.items)
            .joinedload(OrderItem.product)
            .joinedload(Product.images)
        )
        .filter(Order.user_id == customer.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )
    delivery_otps = {
        o.id: decrypt_delivery_otp(o.delivery_otp_encrypted, o.id)
        for o in orders
        if o.order_status not in ("delivered", "cancelled") and o.delivery_otp_encrypted
    }
    return_eligibility, returns_by_order = build_customer_item_return_eligibility(db, orders=orders)
    store_settings = get_store_settings(db)
    ctx = _base_context(request, db, customer, active_nav="orders", auth_page_role="protected")
    ctx.update(
        {
            "orders": orders,
            "delivery_otps": delivery_otps,
            "return_eligibility": return_eligibility,
            "returns_by_order": returns_by_order,
            "return_window_days": store_settings.return_window_days,
        }
    )
    return _render_customer_page(request, "customer/orders.html", ctx, customer=customer)


@router.get("/support", response_class=HTMLResponse)
def customer_support_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/support", request=request)
    tickets = list_customer_tickets(db, customer)
    orders = (
        db.query(Order)
        .filter(Order.user_id == customer.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(25)
        .all()
    )
    ctx = _base_context(request, db, customer, active_nav="support", auth_page_role="protected")
    ctx.update({"tickets": tickets, "orders": orders})
    return _render_customer_page(request, "customer/support.html", ctx, customer=customer)
