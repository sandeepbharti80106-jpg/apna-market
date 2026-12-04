"""Authentication dependencies for strictly separated customer and admin identities."""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import AdminUser, User
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    decode_access_token,
)


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        return token or None
    return None


def _get_customer_token(request: Request) -> str | None:
    bearer = _extract_bearer_token(request)
    if bearer:
        return bearer
    return request.cookies.get(CUSTOMER_COOKIE_NAME)


def _get_admin_token(request: Request) -> str | None:
    bearer = _extract_bearer_token(request)
    if bearer:
        return bearer
    return request.cookies.get(ADMIN_COOKIE_NAME)


def get_current_customer_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> User | None:
    """Return active customer from Bearer token or customer cookie, else None."""
    token = _get_customer_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or payload.get("role") != "customer":
        return None
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        return None
    user = (
        db.query(User)
        .filter(
            User.id == int(sub),
            User.is_active.is_(True),
            User.is_deleted.is_(False),
        )
        .first()
    )
    return user


def get_current_customer(
    request: Request,
    customer: User | None = Depends(get_current_customer_optional),
) -> User:
    """Require an authenticated active customer account."""
    if customer is None:
        token = _get_customer_token(request)
        if token:
            payload = decode_access_token(token)
            if payload and payload.get("role") == "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Customer account required for this action.",
                )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in as a customer.",
        )
    return customer


def get_current_admin_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> AdminUser | None:
    """Return active AdminUser from Bearer token or admin cookie, else None."""
    token = _get_admin_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or payload.get("role") != "admin":
        return None
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        return None
    admin = (
        db.query(AdminUser)
        .filter(
            AdminUser.id == int(sub),
            AdminUser.is_active.is_(True),
        )
        .first()
    )
    return admin


def get_current_admin(
    request: Request,
    admin: AdminUser | None = Depends(get_current_admin_optional),
) -> AdminUser:
    """Require an authenticated active administrator; reject customer tokens with 403."""
    if admin is None:
        bearer = _extract_bearer_token(request)
        if bearer:
            payload = decode_access_token(bearer)
            if payload and payload.get("role") == "customer":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Administrator access denied for customer accounts.",
                )
        elif request.cookies.get(CUSTOMER_COOKIE_NAME) and not request.cookies.get(
            ADMIN_COOKIE_NAME
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access denied for customer accounts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
        )
    return admin
