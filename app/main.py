"""FastAPI application entrypoint and factory for Apna Market."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.config import settings
from app.database import get_db
from app.routers.admin.auth import router as admin_auth_router
from app.routers.admin.banners import router as admin_banners_router
from app.routers.admin.categories import router as admin_categories_router
from app.routers.admin.customers import router as admin_customers_router
from app.routers.admin.dashboard import router as admin_dashboard_router
from app.routers.admin.orders import router as admin_orders_router
from app.routers.admin.pages import router as admin_pages_router
from app.routers.admin.products import router as admin_products_router
from app.routers.admin.reports import router as admin_reports_router
from app.routers.customer.auth import router as customer_auth_router
from app.routers.customer.cart import router as customer_cart_router
from app.routers.customer.orders import orders_router, payments_router
from app.routers.customer.pages import router as customer_pages_router
from app.routers.customer.products import categories_router, products_router
from app.routers.customer.profile import router as customer_profile_router
from app.routers.customer.wishlist import router as customer_wishlist_router

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"


def ensure_runtime_directories() -> None:
    """Create required static and upload directories if they do not exist."""
    for sub in ("products", "categories", "banners"):
        (settings.upload_path / sub).mkdir(parents=True, exist_ok=True)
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
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    application.mount(
        "/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads"
    )

    application.include_router(customer_auth_router)
    application.include_router(products_router)
    application.include_router(categories_router)
    application.include_router(customer_cart_router)
    application.include_router(customer_wishlist_router)
    application.include_router(orders_router)
    application.include_router(payments_router)
    application.include_router(customer_profile_router)
    application.include_router(admin_auth_router)
    application.include_router(admin_dashboard_router)
    application.include_router(admin_products_router)
    application.include_router(admin_categories_router)
    application.include_router(admin_orders_router)
    application.include_router(admin_customers_router)
    application.include_router(admin_banners_router)
    application.include_router(admin_reports_router)
    application.include_router(admin_pages_router)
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
