"""Database-backed persistent authentication session and refresh-token service."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Request, Response
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models.shopkeeper import Shopkeeper
from app.models.user import AdminSession, AdminUser, User, UserSession
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    clear_admin_auth_cookies,
    clear_customer_auth_cookies,
    clear_shopkeeper_auth_cookies,
    create_access_token,
    decode_access_token_ignore_exp,
    generate_csrf_token,
    generate_refresh_token,
    generate_session_id,
    hash_refresh_token,
    parse_refresh_token,
    verify_refresh_token,
)

_REFRESH_RACE_GRACE_SECONDS = 15


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def create_persistent_session(
    db: Session,
    *,
    user: User,
    role: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[UserSession, str, str]:
    """Create a database-backed UserSession and issue short-lived JWT + persistent refresh token."""
    now = datetime.now(timezone.utc)
    sid = generate_session_id()
    raw_refresh = generate_refresh_token(sid)
    refresh_hash = hash_refresh_token(raw_refresh)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = UserSession(
        user_id=user.id,
        role=role,
        session_id=sid,
        refresh_token_hash=refresh_hash,
        expires_at=expires_at,
        last_used_at=now,
        user_agent=user_agent[:300] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    claims: dict[str, Any] = {"email": user.email, "sid": sid}
    if extra_claims:
        claims.update(extra_claims)
    access_token = create_access_token(
        subject=user.id,
        role=role,
        extra_claims=claims,
    )
    return session, access_token, raw_refresh


def validate_active_session_sid(
    db: Session,
    *,
    sid: str,
    user_id: int,
    role: str,
) -> bool:
    """Confirm a JWT's session ID belongs to an active, unrevoked, non-expired DB session."""
    if not sid:
        return False
    record = (
        db.query(UserSession)
        .filter(
            UserSession.session_id == sid,
            UserSession.user_id == user_id,
            UserSession.role == role,
        )
        .first()
    )
    if record is None or record.revoked_at is not None:
        return False
    expires_at = _as_utc(record.expires_at)
    now = datetime.now(timezone.utc)
    if expires_at is None or expires_at <= now:
        return False
    return True


def refresh_persistent_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    expected_role: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[UserSession, User, Shopkeeper | None, str, str | None] | None:
    """Validate & rotate a persistent refresh token, returning fresh access JWT (+ rotated refresh)."""
    parsed = parse_refresh_token(raw_refresh_token)
    if parsed is None or not raw_refresh_token:
        return None
    sid, _ = parsed

    record = (
        db.query(UserSession)
        .filter(
            UserSession.session_id == sid,
            UserSession.role == expected_role,
        )
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if record is None or record.revoked_at is not None:
        return None

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(record.expires_at)
    if expires_at is None or expires_at <= now:
        record.revoked_at = now
        record.revoked_reason = "refresh_expired"
        db.commit()
        return None

    is_current = verify_refresh_token(raw_refresh_token, record.refresh_token_hash)
    prev_exp = _as_utc(record.previous_refresh_expires_at)
    is_grace = bool(
        not is_current
        and record.previous_refresh_hash
        and prev_exp is not None
        and prev_exp > now
        and verify_refresh_token(raw_refresh_token, record.previous_refresh_hash)
    )

    if not is_current and not is_grace:
        # Possible replay of a stale rotated refresh token -> revoke session immediately
        record.revoked_at = now
        record.revoked_reason = "refresh_token_mismatch"
        db.commit()
        return None

    user = (
        db.query(User)
        .filter(
            User.id == record.user_id,
            User.role == expected_role,
            User.is_active.is_(True),
            User.is_deleted.is_(False),
        )
        .first()
    )
    if user is None:
        record.revoked_at = now
        record.revoked_reason = "account_inactive_or_deleted"
        db.commit()
        return None

    shopkeeper: Shopkeeper | None = None
    if expected_role == "shopkeeper":
        shopkeeper = (
            db.query(Shopkeeper)
            .options(joinedload(Shopkeeper.user), joinedload(Shopkeeper.shops))
            .filter(
                Shopkeeper.user_id == user.id,
                Shopkeeper.is_deleted.is_(False),
                Shopkeeper.approval_status == "approved",
            )
            .first()
        )
        if shopkeeper is None:
            record.revoked_at = now
            record.revoked_reason = "shopkeeper_not_approved_or_suspended"
            db.commit()
            return None

    new_refresh_raw: str | None = None
    if is_current:
        new_refresh_raw = generate_refresh_token(record.session_id)
        record.previous_refresh_hash = record.refresh_token_hash
        record.previous_refresh_expires_at = now + timedelta(seconds=_REFRESH_RACE_GRACE_SECONDS)
        record.refresh_token_hash = hash_refresh_token(new_refresh_raw)
        record.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    record.last_used_at = now
    if user_agent:
        record.user_agent = user_agent[:300]
    if ip_address:
        record.ip_address = ip_address[:64]
    db.commit()
    db.refresh(record)

    new_access_token = create_access_token(
        subject=user.id,
        role=expected_role,
        extra_claims={"email": user.email, "sid": record.session_id},
    )
    return record, user, shopkeeper, new_access_token, new_refresh_raw


def revoke_session_by_tokens(
    db: Session,
    *,
    access_token: str | None = None,
    raw_refresh_token: str | None = None,
    role: str | None = None,
    reason: str = "user_logout",
) -> bool:
    """Revoke matching active UserSession in DB from access JWT sid or refresh cookie."""
    sids: set[str] = set()
    parsed = parse_refresh_token(raw_refresh_token)
    if parsed is not None:
        sids.add(parsed[0])

    if access_token:
        claims = decode_access_token_ignore_exp(access_token)
        if claims and claims.get("sid"):
            sids.add(str(claims["sid"]))

    if not sids:
        return False

    now = datetime.now(timezone.utc)
    stmt = (
        update(UserSession)
        .where(
            UserSession.session_id.in_(list(sids)),
            UserSession.revoked_at.is_(None),
        )
    )
    if role:
        stmt = stmt.where(UserSession.role == role)
    result = db.execute(stmt.values(revoked_at=now, revoked_reason=reason))
    db.commit()
    return (result.rowcount or 0) > 0


def revoke_all_user_sessions(
    db: Session,
    *,
    user_id: int,
    reason: str = "security_revocation",
    exclude_session_id: str | None = None,
    auto_commit: bool = False,
) -> int:
    """Immediately revoke every active persistent session for a user account."""
    now = datetime.now(timezone.utc)
    stmt = (
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    )
    if exclude_session_id:
        stmt = stmt.where(UserSession.session_id != exclude_session_id)
    result = db.execute(stmt.values(revoked_at=now, revoked_reason=reason))
    if auto_commit:
        db.commit()
    return int(result.rowcount or 0)


def apply_role_auth_cookies(
    response: Response,
    *,
    role: str,
    access_token: str,
    refresh_token: str | None = None,
    csrf_token: str | None = None,
) -> str:
    """Write persistent HttpOnly access/refresh cookies plus CSRF cookie onto response."""
    now = datetime.now(timezone.utc)
    access_cookie = (
        SHOPKEEPER_COOKIE_NAME if role == "shopkeeper" else CUSTOMER_COOKIE_NAME
    )
    refresh_cookie = (
        SHOPKEEPER_REFRESH_COOKIE_NAME
        if role == "shopkeeper"
        else CUSTOMER_REFRESH_COOKIE_NAME
    )

    access_max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    access_expires = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    response.set_cookie(
        key=access_cookie,
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=access_max_age,
        expires=access_expires,
        path="/",
    )

    if refresh_token is not None:
        refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
        refresh_expires = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        response.set_cookie(
            key=refresh_cookie,
            value=refresh_token,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
            max_age=refresh_max_age,
            expires=refresh_expires,
            path="/",
        )

    csrf_val = csrf_token or generate_csrf_token()
    csrf_max_age = max(86400, settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400)
    csrf_expires = now + timedelta(seconds=csrf_max_age)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_val,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=csrf_max_age,
        expires=csrf_expires,
        path="/",
    )
    return csrf_val


def queue_cookie_operation(request: Request, op: dict[str, Any]) -> None:
    """Defer cookie updates on Request so HTTP middleware applies them to any Response object."""
    ops = getattr(request.state, "_pending_cookie_ops", None)
    if ops is None:
        ops = []
        request.state._pending_cookie_ops = ops
    ops.append(op)


def flush_pending_cookie_operations(request: Request, response: Response) -> None:
    """Apply deferred auth cookie set/clear operations onto the outgoing FastAPI Response."""
    ops = getattr(request.state, "_pending_cookie_ops", None)
    if not ops:
        return
    for op in ops:
        kind = op.get("kind")
        if kind == "set_role":
            apply_role_auth_cookies(
                response,
                role=op["role"],
                access_token=op["access_token"],
                refresh_token=op.get("refresh_token"),
                csrf_token=op.get("csrf_token"),
            )
        elif kind == "clear_customer":
            has_other = bool(
                request.cookies.get(ADMIN_COOKIE_NAME)
                or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
                or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
                or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
            )
            clear_customer_auth_cookies(response, include_csrf=not has_other)
        elif kind == "clear_shopkeeper":
            has_other = bool(
                request.cookies.get(ADMIN_COOKIE_NAME)
                or request.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
                or request.cookies.get(CUSTOMER_COOKIE_NAME)
                or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
            )
            clear_shopkeeper_auth_cookies(response, include_csrf=not has_other)
        elif kind == "set_admin":
            apply_admin_auth_cookies(
                response,
                access_token=op["access_token"],
                refresh_token=op.get("refresh_token"),
                csrf_token=op.get("csrf_token"),
            )
        elif kind == "clear_admin":
            has_other = bool(
                request.cookies.get(CUSTOMER_COOKIE_NAME)
                or request.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
                or request.cookies.get(SHOPKEEPER_COOKIE_NAME)
                or request.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
            )
            clear_admin_auth_cookies(response, include_csrf=not has_other)


def create_admin_persistent_session(
    db: Session,
    *,
    admin: AdminUser,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[AdminSession, str, str]:
    """Create a database-backed AdminSession and return (session, access_jwt, raw_refresh)."""
    now = datetime.now(timezone.utc)
    sid = generate_session_id()
    raw_refresh = generate_refresh_token(sid)
    refresh_hash = hash_refresh_token(raw_refresh)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = AdminSession(
        admin_id=admin.id,
        session_id=sid,
        refresh_token_hash=refresh_hash,
        expires_at=expires_at,
        last_used_at=now,
        user_agent=user_agent[:300] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    access_token = create_access_token(
        subject=admin.id,
        role="admin",
        extra_claims={"email": admin.email, "admin_role": admin.role, "sid": sid},
    )
    return session, access_token, raw_refresh


def validate_active_admin_session_sid(
    db: Session,
    *,
    sid: str,
    admin_id: int,
) -> bool:
    """Confirm an admin JWT's session ID belongs to an active, unrevoked, non-expired AdminSession."""
    if not sid:
        return False
    record = (
        db.query(AdminSession)
        .filter(
            AdminSession.session_id == sid,
            AdminSession.admin_id == admin_id,
        )
        .first()
    )
    if record is None or record.revoked_at is not None:
        return False
    expires_at = _as_utc(record.expires_at)
    now = datetime.now(timezone.utc)
    if expires_at is None or expires_at <= now:
        return False
    return True


def refresh_admin_persistent_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[AdminSession, AdminUser, str, str | None] | None:
    """Validate & rotate a persistent admin refresh token, returning fresh access JWT + refresh."""
    parsed = parse_refresh_token(raw_refresh_token)
    if parsed is None or not raw_refresh_token:
        return None
    sid, _ = parsed

    record = (
        db.query(AdminSession)
        .filter(AdminSession.session_id == sid)
        .execution_options(populate_existing=True)
        .with_for_update()
        .first()
    )
    if record is None or record.revoked_at is not None:
        return None

    now = datetime.now(timezone.utc)
    expires_at = _as_utc(record.expires_at)
    if expires_at is None or expires_at <= now:
        record.revoked_at = now
        record.revoked_reason = "refresh_expired"
        db.commit()
        return None

    is_current = verify_refresh_token(raw_refresh_token, record.refresh_token_hash)
    prev_exp = _as_utc(record.previous_refresh_expires_at)
    is_grace = bool(
        not is_current
        and record.previous_refresh_hash
        and prev_exp is not None
        and prev_exp > now
        and verify_refresh_token(raw_refresh_token, record.previous_refresh_hash)
    )

    if not is_current and not is_grace:
        record.revoked_at = now
        record.revoked_reason = "refresh_token_mismatch"
        db.commit()
        return None

    admin = (
        db.query(AdminUser)
        .filter(AdminUser.id == record.admin_id, AdminUser.is_active.is_(True))
        .first()
    )
    if admin is None:
        record.revoked_at = now
        record.revoked_reason = "admin_inactive"
        db.commit()
        return None

    new_refresh_raw: str | None = None
    if is_current:
        new_refresh_raw = generate_refresh_token(record.session_id)
        record.previous_refresh_hash = record.refresh_token_hash
        record.previous_refresh_expires_at = now + timedelta(seconds=_REFRESH_RACE_GRACE_SECONDS)
        record.refresh_token_hash = hash_refresh_token(new_refresh_raw)
        record.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    record.last_used_at = now
    if user_agent:
        record.user_agent = user_agent[:300]
    if ip_address:
        record.ip_address = ip_address[:64]
    db.commit()
    db.refresh(record)

    new_access_token = create_access_token(
        subject=admin.id,
        role="admin",
        extra_claims={"email": admin.email, "admin_role": admin.role, "sid": record.session_id},
    )
    return record, admin, new_access_token, new_refresh_raw


def revoke_admin_session_by_tokens(
    db: Session,
    *,
    access_token: str | None = None,
    raw_refresh_token: str | None = None,
    reason: str = "admin_logout",
) -> bool:
    """Revoke matching active AdminSession in DB from access JWT sid or refresh cookie."""
    sids: set[str] = set()
    parsed = parse_refresh_token(raw_refresh_token)
    if parsed is not None:
        sids.add(parsed[0])

    if access_token:
        claims = decode_access_token_ignore_exp(access_token)
        if claims and claims.get("sid"):
            sids.add(str(claims["sid"]))

    if not sids:
        return False

    now = datetime.now(timezone.utc)
    result = db.execute(
        update(AdminSession)
        .where(
            AdminSession.session_id.in_(list(sids)),
            AdminSession.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoked_reason=reason)
    )
    db.commit()
    return (result.rowcount or 0) > 0


def apply_admin_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str | None = None,
    csrf_token: str | None = None,
) -> str:
    """Write persistent HttpOnly admin access/refresh cookies plus CSRF cookie onto response."""
    now = datetime.now(timezone.utc)
    access_max_age = settings.ADMIN_TOKEN_EXPIRE_MINUTES * 60
    access_expires = now + timedelta(minutes=settings.ADMIN_TOKEN_EXPIRE_MINUTES)
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=access_max_age,
        expires=access_expires,
        path="/",
    )

    if refresh_token is not None:
        refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
        refresh_expires = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        response.set_cookie(
            key=ADMIN_REFRESH_COOKIE_NAME,
            value=refresh_token,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
            max_age=refresh_max_age,
            expires=refresh_expires,
            path="/",
        )

    csrf_val = csrf_token or generate_csrf_token()
    csrf_max_age = max(86400, settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400)
    csrf_expires = now + timedelta(seconds=csrf_max_age)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_val,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=csrf_max_age,
        expires=csrf_expires,
        path="/",
    )
    return csrf_val
