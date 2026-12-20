"""Admin authentication REST API routes (/api/admin/auth/*). No public registration."""

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_admin_optional
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.user import AdminLoginRequest, AdminResponse
from app.services.auth_service import authenticate_admin_session
from app.services.session_service import (
    apply_admin_auth_cookies,
    refresh_admin_persistent_session,
    revoke_admin_session_by_tokens,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    apply_no_store_headers,
    clear_admin_auth_cookies,
)

router = APIRouter(prefix="/api/admin/auth", tags=["Admin Auth"])


class _AdminRefreshRequest(BaseModel):
    refresh_token: str | None = None


@router.post("/login")
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("admin_login", max_requests=10, window_seconds=60)),
) -> dict:
    admin, token, refresh_token = authenticate_admin_session(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    csrf_token = apply_admin_auth_cookies(
        response,
        access_token=token,
        refresh_token=refresh_token,
    )
    apply_no_store_headers(response)

    return {
        "message": "Admin authentication successful.",
        "access_token": token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "role": "admin",
        "csrf_token": csrf_token,
        "redirect_url": "/admin/dashboard",
        "admin": AdminResponse.model_validate(admin).model_dump(mode="json"),
    }


@router.post("/refresh")
def admin_refresh(
    request: Request,
    response: Response,
    payload: _AdminRefreshRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_refresh = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    )
    refreshed = refresh_admin_persistent_session(
        db,
        raw_refresh_token=raw_refresh,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    if refreshed is None:
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
        )
        clear_admin_auth_cookies(response, include_csrf=not has_other)
        apply_no_store_headers(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator session expired or revoked. Please sign in again.",
        )

    _, admin, access_token, new_refresh = refreshed
    csrf_token = apply_admin_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh,
    )
    apply_no_store_headers(response)
    return {
        "message": "Administrator session refreshed.",
        "access_token": access_token,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "admin": AdminResponse.model_validate(admin).model_dump(mode="json"),
    }


@router.post("/logout")
def admin_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    revoke_admin_session_by_tokens(
        db,
        access_token=request.cookies.get(ADMIN_COOKIE_NAME),
        raw_refresh_token=request.cookies.get(ADMIN_REFRESH_COOKIE_NAME),
        reason="admin_logout",
    )
    has_other = bool(
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    )
    clear_admin_auth_cookies(response, include_csrf=not has_other)
    apply_no_store_headers(response)
    return {"message": "Admin logged out successfully.", "redirect_url": "/admin/login"}


@router.get("/session")
def admin_session_status(
    request: Request,
    response: Response,
    admin: AdminUser | None = Depends(get_current_admin_optional),
) -> dict:
    apply_no_store_headers(response)
    if admin is None and (
        request.cookies.get(ADMIN_COOKIE_NAME)
        or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    ):
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
        )
        clear_admin_auth_cookies(response, include_csrf=not has_other)
    return {"authenticated": admin is not None}


@router.get("/me", response_model=AdminResponse)
def admin_me(current_admin: AdminUser = Depends(require_admin)) -> AdminUser:
    return current_admin
