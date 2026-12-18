"""Customer authentication REST API routes (/api/auth/*)."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies.auth import get_current_customer_optional
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.user import (
    CustomerLoginRequest,
    CustomerRegisterRequest,
    CustomerResponse,
    ForgotPasswordRequest,
    ResendOTPRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.services.auth_service import (
    authenticate_customer,
    register_customer,
    request_password_reset,
    resend_customer_otp,
    reset_customer_password,
    verify_customer_email,
)
from app.utils.i18n import get_request_language, localize_api_message
from app.utils.rate_limit import rate_limit
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    apply_no_store_headers,
    clear_customer_auth_cookies,
    generate_csrf_token,
)

router = APIRouter(prefix="/api/auth", tags=["Customer Auth"])


def _set_customer_cookies(response: Response, token: str) -> str:
    csrf_token = generate_csrf_token()
    max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=CUSTOMER_COOKIE_NAME,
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
def api_register(
    payload: CustomerRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_register", max_requests=10, window_seconds=60)),
) -> dict:
    user = register_customer(db, payload)
    lang = get_request_language(request)
    return {
        "message": localize_api_message(
            "Registration successful. Please verify your email using the OTP sent to your inbox.",
            lang,
        ),
        "user": CustomerResponse.model_validate(user).model_dump(mode="json"),
    }


@router.post("/login")
def api_login(
    payload: CustomerLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_login", max_requests=15, window_seconds=60)),
) -> dict:
    user, token = authenticate_customer(db, payload)
    csrf_token = _set_customer_cookies(response, token)
    apply_no_store_headers(response)
    lang = get_request_language(request)
    return {
        "message": localize_api_message("Login successful.", lang),
        "access_token": token,
        "token_type": "bearer",
        "role": "customer",
        "csrf_token": csrf_token,
        "user": CustomerResponse.model_validate(user).model_dump(mode="json"),
    }


@router.post("/logout")
def api_logout(request: Request, response: Response) -> dict:
    has_admin_cookie = bool(request.cookies.get(ADMIN_COOKIE_NAME))
    clear_customer_auth_cookies(response, include_csrf=not has_admin_cookie)
    apply_no_store_headers(response)
    lang = get_request_language(request)
    return {
        "message": localize_api_message("Logged out successfully.", lang),
        "redirect_url": "/",
    }


@router.get("/session")
def api_session_status(
    request: Request,
    response: Response,
    customer: User | None = Depends(get_current_customer_optional),
) -> dict:
    """Return minimal boolean customer session status without exposing tokens or user details."""
    apply_no_store_headers(response)
    if customer is None and request.cookies.get(CUSTOMER_COOKIE_NAME):
        has_admin_cookie = bool(request.cookies.get(ADMIN_COOKIE_NAME))
        clear_customer_auth_cookies(response, include_csrf=not has_admin_cookie)
    return {
        "authenticated": customer is not None,
        "email_verified": bool(customer and customer.is_email_verified),
    }


@router.post("/verify-email")
def api_verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_verify_otp", max_requests=15, window_seconds=60)),
) -> dict:
    user = verify_customer_email(db, payload.email, payload.otp)
    lang = get_request_language(request)
    return {
        "message": localize_api_message("Email verified successfully.", lang),
        "user": CustomerResponse.model_validate(user).model_dump(mode="json"),
    }


@router.post("/resend-otp")
def api_resend_otp(
    payload: ResendOTPRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_resend_otp", max_requests=5, window_seconds=60)),
) -> dict:
    resend_customer_otp(db, payload.email, payload.purpose)
    lang = get_request_language(request)
    return {
        "message": localize_api_message(
            "If an account exists for that email, a new OTP has been sent.",
            lang,
        )
    }


@router.post("/forgot-password")
def api_forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_forgot_password", max_requests=5, window_seconds=60)),
) -> dict:
    request_password_reset(db, payload.email)
    lang = get_request_language(request)
    return {
        "message": localize_api_message(
            "If your email is registered, a password reset OTP has been sent.",
            lang,
        )
    }


@router.post("/reset-password")
def api_reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("auth_reset_password", max_requests=10, window_seconds=60)),
) -> dict:
    reset_customer_password(db, payload.email, payload.otp, payload.new_password)
    lang = get_request_language(request)
    return {
        "message": localize_api_message(
            "Password reset successful. You can now log in.",
            lang,
        )
    }


@router.get("/me", response_model=CustomerResponse)
def api_me(current_customer: User = Depends(require_customer)) -> User:
    return current_customer
