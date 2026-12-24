"""FastAPI application entrypoint and factory for Apna Market."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.config import settings
from app.database import get_db
from app.routers.admin.auth import router as admin_auth_router
from app.routers.admin.banners import router as admin_banners_router
from app.routers.admin.brands import router as admin_brands_router
from app.routers.admin.categories import router as admin_categories_router
from app.routers.admin.customers import router as admin_customers_router
from app.routers.admin.dashboard import router as admin_dashboard_router
from app.routers.admin.knowledge_base import router as admin_knowledge_base_router
from app.routers.admin.launches import router as admin_launches_router
from app.routers.admin.orders import router as admin_orders_router
from app.routers.admin.pages import router as admin_pages_router
from app.routers.admin.products import router as admin_products_router
from app.routers.admin.reports import router as admin_reports_router
from app.routers.admin.returns import router as admin_returns_router
from app.routers.admin.settings import router as admin_settings_router
from app.routers.admin.shopkeepers import router as admin_shopkeepers_router
from app.routers.admin.shops import router as admin_shops_router
from app.routers.admin.support import router as admin_support_router
from app.routers.admin.warranties import router as admin_warranties_router
from app.routers.shopkeeper.auth import router as shopkeeper_auth_router
from app.routers.shopkeeper.dashboard import router as shopkeeper_dashboard_router
from app.routers.shopkeeper.orders import router as shopkeeper_orders_router
from app.routers.shopkeeper.pages import router as shopkeeper_pages_router
from app.routers.shopkeeper.products import router as shopkeeper_products_router
from app.routers.shopkeeper.reports import router as shopkeeper_reports_router
from app.routers.shopkeeper.returns import router as shopkeeper_returns_router
from app.routers.shopkeeper.shops import router as shopkeeper_shops_router
from app.routers.customer.ai import router as customer_ai_router
from app.routers.customer.auth import router as customer_auth_router
from app.routers.customer.brands import router as customer_brands_router
from app.routers.customer.cart import router as customer_cart_router
from app.routers.customer.launches import router as customer_launches_router
from app.routers.customer.orders import orders_router, payments_router
from app.routers.customer.pages import router as customer_pages_router
from app.routers.customer.products import categories_router, products_router
from app.routers.customer.profile import router as customer_profile_router
from app.routers.customer.returns import router as customer_returns_router
from app.routers.customer.seo import router as customer_seo_router
from app.routers.customer.shops import router as customer_shops_router
from app.routers.customer.support import router as customer_support_router
from app.routers.customer.warranty import router as customer_warranty_router
from app.routers.customer.wishlist import router as customer_wishlist_router
from app.services.session_service import flush_pending_cookie_operations
from app.utils.i18n import (
    get_request_language,
    localize_api_message,
    localize_validation_error_msg,
)
from app.utils.security import apply_no_store_headers

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"


def ensure_runtime_directories() -> None:
    """Create required static, upload, and backup directories if they do not exist."""
    for sub in (
        "products",
        "categories",
        "banners",
        "shops",
        "returns",
        "brands",
        "launches",
        "warranty",
    ):
        (settings.upload_path / sub).mkdir(parents=True, exist_ok=True)
    settings.backup_path.mkdir(parents=True, exist_ok=True)
    for role in ("customer", "admin"):
        for kind in ("css", "js", "images"):
            (STATIC_DIR / role / kind).mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application startup and shutdown lifecycle handler."""
    ensure_runtime_directories()
    yield


def create_app() -> FastAPI:
    """Create and configure the Apna Market FastAPI application."""
    ensure_runtime_directories()

    application = FastAPI(
        title=settings.APP_NAME,
        version=__version__,
        debug=settings.DEBUG,
        docs_url="/docs" if settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if settings.APP_ENV != "production" else None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        flush_pending_cookie_operations(request, response)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        cam_policy = (
            "camera=(self)"
            if (request.url.path.startswith("/admin") or request.url.path.startswith("/shopkeeper"))
            else "camera=()"
        )
        response.headers.setdefault(
            "Permissions-Policy", f"geolocation=(), microphone=(), {cam_policy}"
        )
        if request.url.path == "/admin" or request.url.path.startswith("/admin/"):
            apply_no_store_headers(response)
        return response

    @application.exception_handler(StarletteHTTPException)
    async def localized_http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = exc.detail
        if (
            isinstance(detail, str)
            and not request.url.path.startswith("/api/admin")
            and not request.url.path.startswith("/admin")
        ):
            lang = get_request_language(request)
            detail = localize_api_message(detail, lang)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail},
            headers=getattr(exc, "headers", None),
        )

    @application.exception_handler(RequestValidationError)
    async def localized_validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = jsonable_encoder(exc.errors())
        if (
            not request.url.path.startswith("/api/admin")
            and not request.url.path.startswith("/admin")
        ):
            lang = get_request_language(request)
            if lang != "en":
                for item in errors:
                    if isinstance(item, dict) and isinstance(item.get("msg"), str):
                        item["msg"] = localize_validation_error_msg(item["msg"], lang)
        return JSONResponse(status_code=422, content={"detail": errors})

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    application.mount(
        "/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads"
    )

    application.include_router(customer_auth_router)
    application.include_router(products_router)
    application.include_router(categories_router)
    application.include_router(customer_shops_router)
    application.include_router(customer_brands_router)
    application.include_router(customer_launches_router)
    application.include_router(customer_warranty_router)
    application.include_router(customer_ai_router)
    application.include_router(customer_seo_router)
    application.include_router(customer_cart_router)
    application.include_router(customer_wishlist_router)
    application.include_router(orders_router)
    application.include_router(payments_router)
    application.include_router(customer_profile_router)
    application.include_router(customer_support_router)
    application.include_router(customer_returns_router)
    application.include_router(admin_auth_router)
    application.include_router(admin_dashboard_router)
    application.include_router(admin_products_router)
    application.include_router(admin_categories_router)
    application.include_router(admin_brands_router)
    application.include_router(admin_shops_router)
    application.include_router(admin_launches_router)
    application.include_router(admin_orders_router)
    application.include_router(admin_returns_router)
    application.include_router(admin_warranties_router)
    application.include_router(admin_knowledge_base_router)
    application.include_router(admin_customers_router)
    application.include_router(admin_banners_router)
    application.include_router(admin_reports_router)
    application.include_router(admin_settings_router)
    application.include_router(admin_shopkeepers_router)
    application.include_router(admin_support_router)
    application.include_router(admin_pages_router)
    application.include_router(shopkeeper_auth_router)
    application.include_router(shopkeeper_dashboard_router)
    application.include_router(shopkeeper_shops_router)
    application.include_router(shopkeeper_products_router)
    application.include_router(shopkeeper_orders_router)
    application.include_router(shopkeeper_returns_router)
    application.include_router(shopkeeper_reports_router)
    application.include_router(shopkeeper_pages_router)
    application.include_router(customer_pages_router)

    @application.get("/health", tags=["System"])
    async def health_check(db: Session = Depends(get_db)) -> JSONResponse:
        dialect = db.bind.dialect.name if db.bind is not None else "unknown"
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        except SQLAlchemyError:
            db_ok = False
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "app": settings.APP_NAME,
                "version": __version__,
                "environment": settings.APP_ENV,
                "database": {
                    "dialect": dialect,
                    "connected": db_ok,
                },
            },
        )

    return application


app = create_app()
