"""Cryptographic helpers for Argon2 password hashing, JWT tokens, OTPs, and CSRF."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from itsdangerous import BadSignature, URLSafeTimedSerializer
import jwt

from app.config import settings

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
)

CUSTOMER_COOKIE_NAME = "am_customer_token"
CUSTOMER_REFRESH_COOKIE_NAME = "am_customer_refresh"
SHOPKEEPER_COOKIE_NAME = "am_shopkeeper_token"
SHOPKEEPER_REFRESH_COOKIE_NAME = "am_shopkeeper_refresh"
ADMIN_COOKIE_NAME = "am_admin_token"
ADMIN_REFRESH_COOKIE_NAME = "am_admin_refresh"
CSRF_COOKIE_NAME = "am_csrf_token"


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored Argon2 hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP."""
    upper = 10**length
    value = secrets.randbelow(upper)
    return f"{value:0{length}d}"


def hash_otp(email: str, purpose: str, otp: str) -> str:
    """Compute keyed HMAC-SHA256 digest of an OTP so plaintext OTPs are never stored."""
    msg = f"{email.strip().lower()}:{purpose}:{otp.strip()}".encode("utf-8")
    key = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, purpose: str, otp: str, stored_hash: str) -> bool:
    """Constant-time comparison of submitted OTP against stored HMAC digest."""
    expected = hash_otp(email, purpose, otp)
    return hmac.compare_digest(expected, stored_hash)


def create_access_token(
    subject: str | int,
    role: str,
    extra_claims: dict[str, Any] | None = None,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed JWT token with role claim ('customer' or 'admin')."""
    now = datetime.now(timezone.utc)
    ttl = expires_minutes or (
        settings.ADMIN_TOKEN_EXPIRE_MINUTES
        if role == "admin"
        else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
        "jti": secrets.token_hex(12),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Decode and validate a JWT access token; returns None on any error."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload
    except jwt.PyJWTError:
        return None


def decode_access_token_ignore_exp(token: str) -> dict[str, Any] | None:
    """Verify JWT signature while allowing expired tokens solely for session revocation."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_exp": False},
        )
        return payload
    except jwt.PyJWTError:
        return None


def generate_session_id() -> str:
    """Generate a high-entropy database session identifier."""
    return secrets.token_hex(16)


def generate_refresh_token(session_id: str) -> str:
    """Generate a high-entropy opaque refresh token scoped to session_id."""
    return f"{session_id}.{secrets.token_urlsafe(36)}"


def parse_refresh_token(raw_token: str | None) -> tuple[str, str] | None:
    """Split `<session_id>.<secret>` refresh token safely."""
    if not raw_token or "." not in raw_token:
        return None
    sid, secret_part = raw_token.split(".", 1)
    sid = sid.strip()
    secret_part = secret_part.strip()
    if not sid or not secret_part:
        return None
    return sid, secret_part


def hash_refresh_token(raw_token: str) -> str:
    """Compute keyed HMAC-SHA256 digest of a refresh token so plaintext secrets never hit the DB."""
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"refresh:{raw_token}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_refresh_token(raw_token: str, stored_hash: str | None) -> bool:
    """Constant-time verification of a refresh token against its stored hash."""
    if not raw_token or not stored_hash:
        return False
    expected = hash_refresh_token(raw_token)
    return hmac.compare_digest(expected, stored_hash)


def generate_csrf_token() -> str:
    """Generate a signed CSRF token suitable for double-submit cookie validation."""
    serializer = URLSafeTimedSerializer(settings.CSRF_SECRET_KEY, salt="am-csrf")
    nonce = secrets.token_urlsafe(24)
    return serializer.dumps(nonce)


def verify_csrf_token(cookie_token: str | None, submitted_token: str | None) -> bool:
    """Validate matching signed CSRF token between cookie and header/form."""
    if not cookie_token or not submitted_token:
        return False
    if not hmac.compare_digest(cookie_token, submitted_token):
        return False
    serializer = URLSafeTimedSerializer(settings.CSRF_SECRET_KEY, salt="am-csrf")
    try:
        max_csrf_age = max(86400, settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400)
        serializer.loads(cookie_token, max_age=max_csrf_age)
        return True
    except BadSignature:
        return False


def _delivery_otp_keys(order_id: int, nonce: bytes) -> tuple[bytes, bytes]:
    master = settings.SECRET_KEY.encode("utf-8")
    enc_key = hmac.new(master, f"deliv-enc:{order_id}:".encode("utf-8") + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(master, f"deliv-mac:{order_id}".encode("utf-8"), hashlib.sha256).digest()
    return enc_key, mac_key


def encrypt_delivery_otp(otp: str, order_id: int) -> str:
    """Encrypt a delivery OTP using authenticated HMAC-SHA256 stream cipher."""
    nonce = secrets.token_bytes(12)
    enc_key, mac_key = _delivery_otp_keys(order_id, nonce)
    plain = otp.strip().encode("utf-8")
    cipher = bytes(b ^ enc_key[i] for i, b in enumerate(plain))
    tag = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(nonce + cipher + tag).decode("ascii")


def decrypt_delivery_otp(token: str | None, order_id: int) -> str | None:
    """Verify tag and decrypt delivery OTP strictly for the authenticated customer view."""
    if not token:
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(raw) < 12 + 16 + 1:
            return None
        nonce = raw[:12]
        tag = raw[-16:]
        cipher = raw[12:-16]
        enc_key, mac_key = _delivery_otp_keys(order_id, nonce)
        expected_tag = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected_tag):
            return None
        plain = bytes(b ^ enc_key[i] for i, b in enumerate(cipher))
        return plain.decode("utf-8")
    except Exception:
        return None


NO_STORE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-store, no-cache, must-revalidate, private, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "Vary": "Cookie",
}


def apply_no_store_headers(response: Any) -> Any:
    """Apply strict anti-caching headers so auth and personalized pages never reuse stale cache/bfcache."""
    for header, value in NO_STORE_HEADERS.items():
        response.headers[header] = value
    return response


def _clear_role_auth_cookies(
    response: Any,
    *,
    token_cookie_name: str,
    refresh_cookie_name: str | None = None,
    include_csrf: bool = False,
) -> None:
    for cookie_key in (token_cookie_name, refresh_cookie_name):
        if cookie_key:
            response.delete_cookie(
                key=cookie_key,
                path="/",
                httponly=True,
                secure=settings.COOKIE_SECURE,
                samesite=settings.COOKIE_SAMESITE,
            )
    if include_csrf:
        response.delete_cookie(
            key=CSRF_COOKIE_NAME,
            path="/",
            httponly=False,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
        )


def clear_customer_auth_cookies(response: Any, *, include_csrf: bool = False) -> None:
    """Clear customer access/refresh cookies (and optionally CSRF cookie) with matching flags."""
    _clear_role_auth_cookies(
        response,
        token_cookie_name=CUSTOMER_COOKIE_NAME,
        refresh_cookie_name=CUSTOMER_REFRESH_COOKIE_NAME,
        include_csrf=include_csrf,
    )


def clear_shopkeeper_auth_cookies(response: Any, *, include_csrf: bool = False) -> None:
    """Clear shopkeeper access/refresh cookies (and optionally CSRF cookie) with matching flags."""
    _clear_role_auth_cookies(
        response,
        token_cookie_name=SHOPKEEPER_COOKIE_NAME,
        refresh_cookie_name=SHOPKEEPER_REFRESH_COOKIE_NAME,
        include_csrf=include_csrf,
    )


def clear_admin_auth_cookies(response: Any, *, include_csrf: bool = False) -> None:
    """Clear admin access/refresh cookies (and optionally CSRF cookie) with matching flags."""
    _clear_role_auth_cookies(
        response,
        token_cookie_name=ADMIN_COOKIE_NAME,
        refresh_cookie_name=ADMIN_REFRESH_COOKIE_NAME,
        include_csrf=include_csrf,
    )
