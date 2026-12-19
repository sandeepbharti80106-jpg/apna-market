"""Authentication dependencies for strictly separated customer, shopkeeper, and admin identities."""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser, User
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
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


def _get_shopkeeper_token(request: Request) -> str | None:
    bearer = _extract_bearer_token(request)
    if bearer:
        return bearer
    return request.cookies.get(SHOPKEEPER_COOKIE_NAME)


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
            User.role == "customer",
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
            if payload and payload.get("role") in ("admin", "shopkeeper"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Customer account required for this action.",
                )
        elif (
            request.cookies.get(SHOPKEEPER_COOKIE_NAME) or request.cookies.get(ADMIN_COOKIE_NAME)
        ) and not request.cookies.get(CUSTOMER_COOKIE_NAME):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Customer account required for this action.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in as a customer.",
        )
    return customer


def get_current_shopkeeper_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Shopkeeper | None:
    """Return active & admin-approved Shopkeeper from Bearer token or cookie, else None."""
    token = _get_shopkeeper_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or payload.get("role") != "shopkeeper":
        return None
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        return None
    shopkeeper = (
        db.query(Shopkeeper)
        .join(User, Shopkeeper.user_id == User.id)
        .options(joinedload(Shopkeeper.user), joinedload(Shopkeeper.shops))
        .filter(
            User.id == int(sub),
            User.role == "shopkeeper",
            User.is_active.is_(True),
            User.is_deleted.is_(False),
            Shopkeeper.is_deleted.is_(False),
            Shopkeeper.approval_status == "approved",
        )
        .first()
    )
    return shopkeeper


def get_current_shopkeeper(
    request: Request,
    db: Session = Depends(get_db),
    shopkeeper: Shopkeeper | None = Depends(get_current_shopkeeper_optional),
) -> Shopkeeper:
    """Require an authenticated, verified, active, and approved shopkeeper."""
    if shopkeeper is not None:
        return shopkeeper

    bearer = _extract_bearer_token(request)
    if bearer:
        payload = decode_access_token(bearer)
        if payload and payload.get("role") in ("customer", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shopkeeper access denied for non-vendor accounts.",
            )
        if payload and payload.get("role") == "shopkeeper" and str(payload.get("sub", "")).isdigit():
            sk = (
                db.query(Shopkeeper)
                .join(User, Shopkeeper.user_id == User.id)
                .filter(User.id == int(payload["sub"]), Shopkeeper.is_deleted.is_(False))
                .first()
            )
            if sk is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Shopkeeper account is not approved or has been suspended.",
                )
    elif (
        request.cookies.get(CUSTOMER_COOKIE_NAME) or request.cookies.get(ADMIN_COOKIE_NAME)
    ) and not request.cookies.get(SHOPKEEPER_COOKIE_NAME):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Shopkeeper access denied for non-vendor accounts.",
        )
    elif request.cookies.get(SHOPKEEPER_COOKIE_NAME):
        payload = decode_access_token(request.cookies[SHOPKEEPER_COOKIE_NAME])
        if payload and payload.get("role") == "shopkeeper" and str(payload.get("sub", "")).isdigit():
            sk = (
                db.query(Shopkeeper)
                .join(User, Shopkeeper.user_id == User.id)
                .filter(User.id == int(payload["sub"]), Shopkeeper.is_deleted.is_(False))
                .first()
            )
            if sk is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Shopkeeper account is not approved or has been suspended.",
                )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Shopkeeper authentication required.",
    )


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
    """Require an authenticated active administrator; reject customer/shopkeeper tokens with 403."""
    if admin is None:
        bearer = _extract_bearer_token(request)
        if bearer:
            payload = decode_access_token(bearer)
            if payload and payload.get("role") in ("customer", "shopkeeper"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Administrator access denied for non-admin accounts.",
                )
        elif (
            request.cookies.get(CUSTOMER_COOKIE_NAME) or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        ) and not request.cookies.get(ADMIN_COOKIE_NAME):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access denied for non-admin accounts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
        )
    return admin
