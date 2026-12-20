"""Role-based permission and CSRF protection dependencies."""

from fastapi import Depends, HTTPException, Request, status

from app.dependencies.auth import get_current_admin, get_current_customer, get_current_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser, User
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    verify_csrf_token,
)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def require_csrf(request: Request) -> None:
    """Enforce signed CSRF validation for cookie-authenticated mutating requests."""
    if request.method.upper() not in UNSAFE_METHODS:
        return

    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return

    has_session_cookie = bool(
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
        or request.cookies.get(ADMIN_COOKIE_NAME)
        or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    )
    if not has_session_cookie:
        return

    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
    header_csrf = request.headers.get("x-csrf-token")
    if not verify_csrf_token(cookie_csrf, header_csrf):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )


def require_customer(
    _: None = Depends(require_csrf),
    customer: User = Depends(get_current_customer),
) -> User:
    """Dependency requiring an authenticated customer plus CSRF validation."""
    return customer


def require_shopkeeper(
    _: None = Depends(require_csrf),
    shopkeeper: Shopkeeper = Depends(get_current_shopkeeper),
) -> Shopkeeper:
    """Dependency requiring an authenticated, approved shopkeeper plus CSRF validation."""
    return shopkeeper


def require_admin(
    _: None = Depends(require_csrf),
    admin: AdminUser = Depends(get_current_admin),
) -> AdminUser:
    """Dependency requiring an authenticated admin plus CSRF validation."""
    return admin
