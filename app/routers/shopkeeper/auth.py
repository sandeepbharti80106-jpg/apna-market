"""Shopkeeper authentication REST API routes (/api/shopkeeper/auth/*)."""

from fastapi import APIRouter, Depends, Request, Response, status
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
    authenticate_shopkeeper,
    register_shopkeeper,
    request_shopkeeper_password_reset,
    resend_shopkeeper_otp,
    reset_shopkeeper_password,
    verify_shopkeeper_email,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    apply_no_store_headers,
    clear_shopkeeper_auth_cookies,
    generate_csrf_token,
)

router = APIRouter(prefix="/api/shopkeeper/auth", tags=["Shopkeeper Auth"])


def _set_shopkeeper_cookies(response: Response, token: str) -> str:
    csrf_token = generate_csrf_token()
    max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=SHOPKEEPER_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=max_age,
        path="/",
    )
    return csrf_token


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
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("shopkeeper_login", max_requests=15, window_seconds=60)),
) -> dict:
    sk, token = authenticate_shopkeeper(db, payload)
    csrf_token = _set_shopkeeper_cookies(response, token)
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


@router.post("/logout")
def api_shopkeeper_logout(request: Request, response: Response) -> dict:
    has_other_session = bool(
        request.cookies.get(CUSTOMER_COOKIE_NAME) or request.cookies.get(ADMIN_COOKIE_NAME)
    )
    clear_shopkeeper_auth_cookies(response, include_csrf=not has_other_session)
    apply_no_store_headers(response)
    return {"message": "Shopkeeper logged out successfully.", "redirect_url": "/shopkeeper/login"}


@router.get("/session")
def api_shopkeeper_session(
    request: Request,
    response: Response,
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
) -> dict:
    apply_no_store_headers(response)
    if shopkeeper is None and request.cookies.get(SHOPKEEPER_COOKIE_NAME):
        has_other_session = bool(
            request.cookies.get(CUSTOMER_COOKIE_NAME) or request.cookies.get(ADMIN_COOKIE_NAME)
        )
        clear_shopkeeper_auth_cookies(response, include_csrf=not has_other_session)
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
