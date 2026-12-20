"""Authentication dependencies for strictly separated customer, shopkeeper, and admin identities."""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminUser, User
from app.services.session_service import (
    queue_cookie_operation,
    refresh_admin_persistent_session,
    refresh_persistent_session,
    validate_active_admin_session_sid,
    validate_active_session_sid,
)
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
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
    """Return active customer from Bearer token, cookie, or persistent refresh cookie."""
    bearer = _extract_bearer_token(request)
    if bearer:
        payload = decode_access_token(bearer)
        if not payload or payload.get("role") != "customer":
            return None
        sub = payload.get("sub")
        if not sub or not str(sub).isdigit():
            return None
        sid = payload.get("sid")
        if sid and not validate_active_session_sid(
            db, sid=str(sid), user_id=int(sub), role="customer"
        ):
            return None
        return (
            db.query(User)
            .filter(
                User.id == int(sub),
                User.role == "customer",
                User.is_active.is_(True),
                User.is_deleted.is_(False),
            )
            .first()
        )

    if getattr(request.state, "_customer_resolved", False):
        return getattr(request.state, "_resolved_customer", None)

    cookie_token = request.cookies.get(CUSTOMER_COOKIE_NAME)
    if cookie_token:
        payload = decode_access_token(cookie_token)
        if payload and payload.get("role") == "customer":
            sub = payload.get("sub")
            if sub and str(sub).isdigit():
                sid = payload.get("sid")
                sid_ok = (not sid) or validate_active_session_sid(
                    db, sid=str(sid), user_id=int(sub), role="customer"
                )
                if sid_ok:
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
                    if user is not None:
                        request.state._customer_resolved = True
                        request.state._resolved_customer = user
                        return user

    raw_refresh = request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    if raw_refresh:
        refreshed = refresh_persistent_session(
            db,
            raw_refresh_token=raw_refresh,
            expected_role="customer",
            user_agent=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
        )
        if refreshed is not None:
            _, user, _, new_access, new_refresh = refreshed
            queue_cookie_operation(
                request,
                {
                    "kind": "set_role",
                    "role": "customer",
                    "access_token": new_access,
                    "refresh_token": new_refresh,
                },
            )
            request.state._customer_resolved = True
            request.state._resolved_customer = user
            return user
        queue_cookie_operation(request, {"kind": "clear_customer"})
    elif cookie_token:
        queue_cookie_operation(request, {"kind": "clear_customer"})

    request.state._customer_resolved = True
    request.state._resolved_customer = None
    return None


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
            request.cookies.get(SHOPKEEPER_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
        ) and not (
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        ):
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
    """Return active & approved Shopkeeper from Bearer token, cookie, or persistent refresh cookie."""
    bearer = _extract_bearer_token(request)
    if bearer:
        payload = decode_access_token(bearer)
        if not payload or payload.get("role") != "shopkeeper":
            return None
        sub = payload.get("sub")
        if not sub or not str(sub).isdigit():
            return None
        sid = payload.get("sid")
        if sid and not validate_active_session_sid(
            db, sid=str(sid), user_id=int(sub), role="shopkeeper"
        ):
            return None
        return (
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

    if getattr(request.state, "_shopkeeper_resolved", False):
        return getattr(request.state, "_resolved_shopkeeper", None)

    cookie_token = request.cookies.get(SHOPKEEPER_COOKIE_NAME)
    if cookie_token:
        payload = decode_access_token(cookie_token)
        if payload and payload.get("role") == "shopkeeper":
            sub = payload.get("sub")
            if sub and str(sub).isdigit():
                sid = payload.get("sid")
                sid_ok = (not sid) or validate_active_session_sid(
                    db, sid=str(sid), user_id=int(sub), role="shopkeeper"
                )
                if sid_ok:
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
                    if shopkeeper is not None:
                        request.state._shopkeeper_resolved = True
                        request.state._resolved_shopkeeper = shopkeeper
                        return shopkeeper

    raw_refresh = request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    if raw_refresh:
        refreshed = refresh_persistent_session(
            db,
            raw_refresh_token=raw_refresh,
            expected_role="shopkeeper",
            user_agent=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
        )
        if refreshed is not None:
            _, _, shopkeeper, new_access, new_refresh = refreshed
            if shopkeeper is not None:
                queue_cookie_operation(
                    request,
                    {
                        "kind": "set_role",
                        "role": "shopkeeper",
                        "access_token": new_access,
                        "refresh_token": new_refresh,
                    },
                )
                request.state._shopkeeper_resolved = True
                request.state._resolved_shopkeeper = shopkeeper
                return shopkeeper
        queue_cookie_operation(request, {"kind": "clear_shopkeeper"})
    elif cookie_token:
        queue_cookie_operation(request, {"kind": "clear_shopkeeper"})

    request.state._shopkeeper_resolved = True
    request.state._resolved_shopkeeper = None
    return None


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
        request.cookies.get(CUSTOMER_COOKIE_NAME)
        or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
        or request.cookies.get(ADMIN_COOKIE_NAME)
        or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    ) and not (
        request.cookies.get(SHOPKEEPER_COOKIE_NAME)
        or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    ):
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
    """Return active AdminUser from Bearer token, cookie, or persistent admin refresh cookie."""
    bearer = _extract_bearer_token(request)
    if bearer:
        payload = decode_access_token(bearer)
        if not payload or payload.get("role") != "admin":
            return None
        sub = payload.get("sub")
        if not sub or not str(sub).isdigit():
            return None
        sid = payload.get("sid")
        if sid and not validate_active_admin_session_sid(db, sid=str(sid), admin_id=int(sub)):
            return None
        return (
            db.query(AdminUser)
            .filter(AdminUser.id == int(sub), AdminUser.is_active.is_(True))
            .first()
        )

    if getattr(request.state, "_admin_resolved", False):
        return getattr(request.state, "_resolved_admin", None)

    cookie_token = request.cookies.get(ADMIN_COOKIE_NAME)
    if cookie_token:
        payload = decode_access_token(cookie_token)
        if payload and payload.get("role") == "admin":
            sub = payload.get("sub")
            if sub and str(sub).isdigit():
                sid = payload.get("sid")
                sid_ok = (not sid) or validate_active_admin_session_sid(
                    db, sid=str(sid), admin_id=int(sub)
                )
                if sid_ok:
                    admin = (
                        db.query(AdminUser)
                        .filter(AdminUser.id == int(sub), AdminUser.is_active.is_(True))
                        .first()
                    )
                    if admin is not None:
                        request.state._admin_resolved = True
                        request.state._resolved_admin = admin
                        return admin

    raw_refresh = request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    if raw_refresh:
        refreshed = refresh_admin_persistent_session(
            db,
            raw_refresh_token=raw_refresh,
            user_agent=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
        )
        if refreshed is not None:
            _, admin, new_access, new_refresh = refreshed
            queue_cookie_operation(
                request,
                {
                    "kind": "set_admin",
                    "access_token": new_access,
                    "refresh_token": new_refresh,
                },
            )
            request.state._admin_resolved = True
            request.state._resolved_admin = admin
            return admin
        queue_cookie_operation(request, {"kind": "clear_admin"})
    elif cookie_token:
        queue_cookie_operation(request, {"kind": "clear_admin"})

    request.state._admin_resolved = True
    request.state._resolved_admin = None
    return None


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
            request.cookies.get(CUSTOMER_COOKIE_NAME)
            or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
            or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
        ) and not (
            request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access denied for non-admin accounts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
        )
    return admin
