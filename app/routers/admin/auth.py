"""Admin authentication REST API routes (/api/admin/auth/*). No public registration."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.user import AdminLoginRequest, AdminResponse
from app.services.auth_service import authenticate_admin
from app.utils.rate_limit import rate_limit
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    generate_csrf_token,
)

router = APIRouter(prefix="/api/admin/auth", tags=["Admin Auth"])


@router.post("/login")
def admin_login(
    payload: AdminLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limit("admin_login", max_requests=10, window_seconds=60)),
) -> dict:
    admin, token = authenticate_admin(db, payload)
    csrf_token = generate_csrf_token()
    max_age = settings.ADMIN_TOKEN_EXPIRE_MINUTES * 60

    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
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

    return {
        "message": "Admin authentication successful.",
        "access_token": token,
        "token_type": "bearer",
        "role": "admin",
        "csrf_token": csrf_token,
        "admin": AdminResponse.model_validate(admin).model_dump(mode="json"),
    }


@router.post("/logout")
def admin_logout(response: Response) -> dict:
    response.delete_cookie(key=ADMIN_COOKIE_NAME, path="/")
    return {"message": "Admin logged out successfully."}


@router.get("/me", response_model=AdminResponse)
def admin_me(current_admin: AdminUser = Depends(require_admin)) -> AdminUser:
    return current_admin
