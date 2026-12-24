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
from app.services.brand_service import get_public_brand_by_ref, list_public_brands
from app.services.knowledge_base_service import list_public_faqs
from app.services.launch_service import list_public_launches
from app.services.product_service import (
    get_active_banners,
    get_active_categories,
    get_compare_products,
    get_frequently_bought_together,
    get_homepage_category_sections,
    get_homepage_showcase_data,
    get_product_detail,
    get_recently_viewed_products,
    get_related_products,
    get_similar_products,
    record_product_view,
    search_products,
)
from app.services.return_service import build_customer_item_return_eligibility
from app.services.review_service import list_product_reviews
from app.services.settings_service import get_store_settings
from app.services.shop_service import (
    _active_product_counts_by_shop,
    get_active_shop_by_ref,
    get_active_shops,
    get_shop_products,
)
from app.services.support_service import list_customer_tickets
from app.services.warranty_service import (
    get_eligible_order_items_for_registration,
    list_customer_registrations,
    list_customer_warranty_claims,
)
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
    store_cfg = get_store_settings(db)
    canonical_url = str(request.url).split("?")[0]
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
        "ai_assistant_enabled": bool(getattr(store_cfg, "ai_assistant_enabled", True)),
        "ai_chatbot_enabled": bool(getattr(store_cfg, "ai_chatbot_enabled", True)),
        "seo_title": "Apna Market — AI Products & Smart Gadgets Store",
        "seo_description": (
            "Discover Apna Market own-brand AI innovations and partner smart gadgets "
            "with verified specs, warranty registration, and smart search."
        ),
        "canonical_url": canonical_url,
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
    showcase = get_homepage_showcase_data(db, customer=customer)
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
    ctx.update(showcase)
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
    if customer:
        record_product_view(db, customer=customer, product_id=product.id)
    related = get_related_products(db, product=product, limit=8)
    similar_products = get_similar_products(db, product=product, limit=4)
    frequently_bought = get_frequently_bought_together(db, product=product, limit=4)
    reviews = list_product_reviews(db, product.id)
    faqs = list_public_faqs(db, product_id=product.id)
    ctx = _base_context(request, db, customer, active_category_id=product.category_id)
    ctx.update(
        {
            "product": product,
            "related_products": related,
            "similar_products": similar_products,
            "frequently_bought": frequently_bought,
            "reviews": reviews,
            "product_faqs": faqs,
            "seo_title": product.seo_title or f"{product.name} | Apna Market AI Store",
            "seo_description": (
                product.seo_description
                or product.short_description
                or (product.description[:155] if product.description else "Smart AI hardware at Apna Market")
            ),
        }
    )
    return _render_customer_page(request, "customer/product_detail.html", ctx, customer=customer)


@router.get("/catalog", response_class=HTMLResponse)
def customer_catalog_page(
    request: Request,
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    shop_id: str | None = Query(default=None),
    brand_id: str | None = Query(default=None),
    product_origin: str | None = Query(default=None),
    best_sellers: bool = Query(default=False),
    new_arrivals: bool = Query(default=False),
    deals: bool = Query(default=False),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    in_stock_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    parsed_cat_id = int(category_id) if category_id and category_id.isdigit() else None
    parsed_shop_id = int(shop_id) if shop_id and shop_id.isdigit() else None
    parsed_brand_id = int(brand_id) if brand_id and brand_id.isdigit() else None
    parsed_origin = (
        product_origin if product_origin in ("own_brand", "third_party") else None
    )
    parsed_min = Decimal(min_price) if min_price and min_price.strip() else None
    parsed_max = Decimal(max_price) if max_price and max_price.strip() else None
    page_size = 24
    products, total = search_products(
        db,
        q=q,
        category_id=parsed_cat_id,
        shop_id=parsed_shop_id,
        brand_id=parsed_brand_id,
        product_origin=parsed_origin,
        is_best_seller=best_sellers,
        is_new_arrival=new_arrivals,
        deals_only=deals,
        min_price=parsed_min,
        max_price=parsed_max,
        sort=sort,
        in_stock_only=in_stock_only,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size))
    brands, _ = list_public_brands(db)
    shops, _, _ = get_active_shops(db, category_id=parsed_cat_id, page_size=100)
    ctx = _base_context(
        request,
        db,
        customer,
        active_nav="catalog",
        active_category_id=parsed_cat_id,
        search_query=q,
    )
    ctx.update(
        {
            "products": products,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "brands": brands,
            "filter_shops": shops,
            "selected_category_id": parsed_cat_id,
            "selected_shop_id": parsed_shop_id,
            "selected_brand_id": parsed_brand_id,
            "selected_origin": parsed_origin or "",
            "best_sellers": best_sellers,
            "new_arrivals": new_arrivals,
            "deals_only": deals,
            "min_price": min_price or "",
            "max_price": max_price or "",
            "sort": sort,
            "in_stock_only": in_stock_only,
            "seo_title": "AI Catalog — Smart Gadgets & Hardware | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/catalog.html", ctx, customer=customer)


@router.get("/brands", response_class=HTMLResponse)
def customer_brands_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    brands, brand_counts = list_public_brands(db)
    own_brands = [b for b in brands if b.is_own_brand]
    partner_brands = [b for b in brands if not b.is_own_brand]
    ctx = _base_context(request, db, customer, active_nav="brands")
    ctx.update(
        {
            "brands": brands,
            "own_brands": own_brands,
            "partner_brands": partner_brands,
            "brand_counts": brand_counts,
            "seo_title": "Brands — Apna Market AI & Partner Hardware",
        }
    )
    return _render_customer_page(request, "customer/brands.html", ctx, customer=customer)


@router.get("/brands/{brand_ref}", response_class=HTMLResponse)
def customer_brand_detail_page(
    request: Request,
    brand_ref: str,
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    brand = get_public_brand_by_ref(db, brand_ref)
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")
    page_size = 24
    products, total = search_products(
        db, brand_id=brand.id, sort=sort, page=page, page_size=page_size
    )
    total_pages = max(1, math.ceil(total / page_size))
    ctx = _base_context(request, db, customer, active_nav="brands")
    ctx.update(
        {
            "brand": brand,
            "products": products,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "sort": sort,
            "seo_title": f"{brand.name} AI Products | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/brand_detail.html", ctx, customer=customer)


@router.get("/our-brand", response_class=HTMLResponse)
def customer_our_brand_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    brands, brand_counts = list_public_brands(db, own_only=True)
    own_products, own_total = search_products(db, product_origin="own_brand", page_size=24)
    own_launches, launch_counts = list_public_launches(db, own_only=True, limit=12)
    ctx = _base_context(request, db, customer, active_nav="our_brand")
    ctx.update(
        {
            "own_brands": brands,
            "brand_counts": brand_counts,
            "own_products": own_products,
            "own_total": own_total,
            "own_launches": own_launches,
            "launch_counts": launch_counts,
            "seo_title": "Our Own AI Brand — Innovation & Hardware | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/our_brand.html", ctx, customer=customer)


@router.get("/innovation-lab", response_class=HTMLResponse)
def customer_innovation_lab_page(
    request: Request,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    launches, launch_counts = list_public_launches(db, limit=50)
    ctx = _base_context(request, db, customer, active_nav="innovation_lab")
    ctx.update(
        {
            "launches": launches,
            "launch_counts": launch_counts,
            "seo_title": "AI Innovation Lab — Upcoming Gadgets & Prototypes | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/innovation_lab.html", ctx, customer=customer)


@router.get("/compare", response_class=HTMLResponse)
def customer_compare_page(
    request: Request,
    ids: str | None = Query(default=None),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    parsed_ids: list[int] = []
    if ids:
        for tok in ids.split(","):
            tok = tok.strip()
            if tok.isdigit():
                parsed_ids.append(int(tok))
    compare_products = get_compare_products(db, parsed_ids)
    spec_keys: list[str] = []
    for prod in compare_products:
        for sp in sorted(prod.specifications, key=lambda x: (x.display_order, x.id)):
            if sp.spec_key not in spec_keys:
                spec_keys.append(sp.spec_key)
    catalog_choices, _ = search_products(db, page_size=40)
    ctx = _base_context(request, db, customer, active_nav="compare")
    ctx.update(
        {
            "compare_products": compare_products,
            "spec_keys": spec_keys,
            "selected_ids": [p.id for p in compare_products],
            "catalog_choices": catalog_choices,
            "seo_title": "Compare AI Gadgets Side-by-Side | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/compare.html", ctx, customer=customer)


@router.get("/warranty", response_class=HTMLResponse)
def customer_warranty_page(
    request: Request,
    order_item_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    if not customer:
        return _login_redirect("/warranty", request=request)
    eligible_items = get_eligible_order_items_for_registration(db, customer)
    registrations = list_customer_registrations(db, customer)
    claims = list_customer_warranty_claims(db, customer)
    ctx = _base_context(request, db, customer, active_nav="warranty", auth_page_role="protected")
    ctx.update(
        {
            "eligible_items": eligible_items,
            "registrations": registrations,
            "claims": claims,
            "selected_order_item_id": order_item_id,
            "seo_title": "Product Registration & Warranty Management | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/warranty.html", ctx, customer=customer)


@router.get("/support/knowledge-base", response_class=HTMLResponse)
def customer_knowledge_base_page(
    request: Request,
    product_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    parsed_pid = int(product_id) if product_id and product_id.isdigit() else None
    faqs = list_public_faqs(db, product_id=parsed_pid, q=q)
    kb_products, _ = search_products(db, page_size=50)
    manuals_products = [p for p in kb_products if p.manual_url or p.setup_guide or p.ai_capabilities]
    ctx = _base_context(request, db, customer, active_nav="knowledge_base")
    ctx.update(
        {
            "faqs": faqs,
            "kb_products": kb_products,
            "manuals_products": manuals_products,
            "selected_product_id": parsed_pid,
            "kb_query": q or "",
            "seo_title": "Product Knowledge Base, Manuals & Troubleshooting | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/knowledge_base.html", ctx, customer=customer)


@router.get("/ai-assistant", response_class=HTMLResponse)
def customer_ai_assistant_page(
    request: Request,
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
):
    categories = get_active_categories(db)
    brands, _ = list_public_brands(db)
    ctx = _base_context(request, db, customer, active_nav="ai_assistant")
    ctx.update(
        {
            "initial_query": q or "",
            "categories": categories,
            "brands": brands,
            "seo_title": "AI Gadget Recommendation Assistant | Apna Market",
        }
    )
    return _render_customer_page(request, "customer/ai_assistant.html", ctx, customer=customer)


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
    product_id: int | None = Query(default=None),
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
    products_list, _ = search_products(db, page_size=60)
    ctx = _base_context(request, db, customer, active_nav="support", auth_page_role="protected")
    ctx.update(
        {
            "tickets": tickets,
            "orders": orders,
            "products_list": products_list,
            "selected_product_id": product_id,
        }
    )
    return _render_customer_page(request, "customer/support.html", ctx, customer=customer)
