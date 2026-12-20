"""Shopkeeper authentication REST API routes (/api/shopkeeper/auth/*)."""

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies.auth import get_current_shopkeeper_optional
from app.dependencies.permissions import require_shopkeeper
from app.models.shopkeeper import Shopkeeper
from app.schemas.shopkeeper import ShopkeeperLoginRequest, ShopkeeperRegisterRequest
from app.schemas.user import (
    ForgotPasswordRequest,
    ResendOTPRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.services.auth_service import (
    authenticate_shopkeeper_session,
    register_shopkeeper,
    request_shopkeeper_password_reset,
    resend_shopkeeper_otp,
    reset_shopkeeper_password,
    verify_shopkeeper_email,
)
from app.services.session_service import (
    apply_role_auth_cookies,
    refresh_persistent_session,
    revoke_session_by_tokens,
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
    clear_shopkeeper_auth_cookies,
)

router = APIRouter(prefix="/api/shopkeeper/auth", tags=["Shopkeeper Auth"])


class _ShopkeeperRefreshRequest(BaseModel):
    refresh_token: str | None = None


def _set_shopkeeper_cookies(
    response: Response, token: str, *, refresh_token: str | None = None
) -> str:
    return apply_role_auth_cookies(
        response,
        role="shopkeeper",
        access_token=token,
        refresh_token=refresh_token,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def api_shopkeeper_register(
    payload: ShopkeeperRegisterRequest,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_register", max_requests=10, window_seconds=60)),
) -> dict:
    sk = register_shopkeeper(db, payload)
    return {
        "message": (
            "Shopkeeper registration submitted! Verify your email via OTP, then wait for administrator approval."
        ),
        "shopkeeper": {
            "id": sk.id,
            "user_id": sk.user_id,
            "full_name": sk.user.full_name,
            "email": sk.user.email,
            "business_name": sk.business_name,
            "approval_status": sk.approval_status,
            "is_email_verified": bool(sk.user.is_email_verified),
        },
    }


@router.post("/verify-email")
def api_shopkeeper_verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_verify_otp", max_requests=15, window_seconds=60)),
) -> dict:
    sk = verify_shopkeeper_email(db, payload.email, payload.otp)
    return {
        "message": (
            "Email verified successfully. Your application is awaiting administrator approval before login."
        ),
        "approval_status": sk.approval_status,
        "is_email_verified": bool(sk.user.is_email_verified),
    }


@router.post("/resend-otp")
def api_shopkeeper_resend_otp(
    payload: ResendOTPRequest,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_resend_otp", max_requests=5, window_seconds=60)),
) -> dict:
    resend_shopkeeper_otp(db, payload.email, payload.purpose)
    return {"message": "If a shopkeeper account exists for that email, a fresh OTP has been sent."}


@router.post("/login")
def api_shopkeeper_login(
    payload: ShopkeeperLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_login", max_requests=15, window_seconds=60)),
) -> dict:
    sk, token, refresh_token = authenticate_shopkeeper_session(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    csrf_token = _set_shopkeeper_cookies(response, token, refresh_token=refresh_token)
    apply_no_store_headers(response)
    return {
        "message": "Shopkeeper login successful.",
        "access_token": token,
        "token_type": "bearer",
        "role": "shopkeeper",
        "csrf_token": csrf_token,
        "shopkeeper": {
            "id": sk.id,
            "user_id": sk.user_id,
            "full_name": sk.user.full_name,
            "email": sk.user.email,
            "business_name": sk.business_name,
            "approval_status": sk.approval_status,
        },
    }


@router.post("/refresh")
def api_shopkeeper_refresh(
    request: Request,
    response: Response,
    payload: _ShopkeeperRefreshRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_refresh = (
        payload.refresh_token if payload and payload.refresh_token else None
    ) or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    refreshed = refresh_persistent_session(
        db,
        raw_refresh_token=raw_refresh,
        expected_role="shopkeeper",
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    if refreshed is None or refreshed[2] is None:
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
        )
        clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
        apply_no_store_headers(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Shopkeeper session expired, revoked, or suspended.",
        )
    _, _, sk, access_token, new_refresh = refreshed
    csrf_token = _set_shopkeeper_cookies(
        response, access_token, refresh_token=new_refresh
    )
    apply_no_store_headers(response)
    return {
        "authenticated": True,
        "access_token": access_token,
        "token_type": "bearer",
        "role": "shopkeeper",
        "csrf_token": csrf_token,
        "shopkeeper": {
            "id": sk.id,
            "user_id": sk.user_id,
            "full_name": sk.user.full_name,
            "email": sk.user.email,
            "business_name": sk.business_name,
            "approval_status": sk.approval_status,
        },
    }


@router.post("/logout")
def api_shopkeeper_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    auth_header = request.headers.get("authorization", "")
    bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
    raw_access = bearer or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
    raw_refresh = request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    revoke_session_by_tokens(
        db,
        access_token=raw_access,
        raw_refresh_token=raw_refresh,
        role="shopkeeper",
        reason="shopkeeper_logout",
    )
    has_other = bool(
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(ADMIN_COOKIE_NAME)
        or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    )
    clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
    apply_no_store_headers(response)
    return {"message": "Shopkeeper logged out successfully.", "redirect_url": "/login"}


@router.get("/session")
def api_shopkeeper_session(
    request: Request,
    response: Response,
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
) -> dict:
    apply_no_store_headers(response)
    if shopkeeper is None and (
        request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ):
        has_other = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
        )
        clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
    return {"authenticated": shopkeeper is not None}


@router.post("/forgot-password")
def api_shopkeeper_forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_forgot", max_requests=5, window_seconds=60)),
) -> dict:
    request_shopkeeper_password_reset(db, payload.email)
    return {"message": "If your shopkeeper email is registered, a reset OTP has been sent."}


@router.post("/reset-password")
def api_shopkeeper_reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_reset", max_requests=10, window_seconds=60)),
) -> dict:
    reset_shopkeeper_password(db, payload.email, payload.otp, payload.new_password)
    return {"message": "Password reset successful. You can now sign in."}


@router.get("/me")
def api_shopkeeper_me(shopkeeper: Shopkeeper = Depends(require_shopkeeper)) -> dict:
    return {
        "id": shopkeeper.id,
        "user_id": shopkeeper.user_id,
        "full_name": shopkeeper.user.full_name,
        "email": shopkeeper.user.email,
        "mobile_number": shopkeeper.user.mobile_number,
        "business_name": shopkeeper.business_name,
        "approval_status": shopkeeper.approval_status,
        "role": "shopkeeper",
    }
