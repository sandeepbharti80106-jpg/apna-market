"""Razorpay payment gateway integration and cryptographic signature verification."""

import hashlib
import hmac
import json

from fastapi import HTTPException, status
import razorpay

from app.config import settings


def is_razorpay_configured() -> bool:
    """Check whether Razorpay key ID and secret are configured (not blank/placeholders)."""
    key_id = settings.RAZORPAY_KEY_ID.strip()
    key_secret = settings.RAZORPAY_KEY_SECRET.strip()
    if not key_id or not key_secret:
        return False
    if "replace" in key_id.lower() or "replace" in key_secret.lower():
        return False
    return True


def get_razorpay_client() -> razorpay.Client:
    """Return configured Razorpay SDK client."""
    if not is_razorpay_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Razorpay test credentials are not configured in environment variables.",
        )
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def create_razorpay_gateway_order(
    *, amount_paise: int, receipt: str, notes: dict[str, str] | None = None
) -> dict:
    """Create a Razorpay Order strictly on the backend using server-calculated paise amount."""
    client = get_razorpay_client()
    payload = {
        "amount": amount_paise,
        "currency": "INR",
        "receipt": receipt,
        "payment_capture": 1,
    }
    if notes:
        payload["notes"] = notes
    try:
        return client.order.create(data=payload)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to initialize Razorpay order: {exc}",
        ) from exc


def create_razorpay_gateway_refund(
    *,
    razorpay_payment_id: str,
    amount_paise: int,
    notes: dict[str, str] | None = None,
) -> dict:
    """Create a Razorpay refund strictly on the server for a captured payment."""
    client = get_razorpay_client()
    payload: dict = {
        "amount": amount_paise,
        "speed": "normal",
    }
    if notes:
        payload["notes"] = notes
    return client.payment.refund(razorpay_payment_id, payload)


def verify_razorpay_signature(
    *,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> bool:
    """Verify Razorpay payment signature on backend using constant-time HMAC-SHA256."""
    secret = settings.RAZORPAY_KEY_SECRET.strip()
    if not secret or "replace" in secret.lower():
        return False
    body = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature.strip())


def verify_razorpay_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    """Verify Razorpay webhook signature header against RAZORPAY_WEBHOOK_SECRET."""
    secret = settings.RAZORPAY_WEBHOOK_SECRET.strip()
    if not secret or not signature or "replace" in secret.lower():
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def sanitize_payment_payload(payload: dict) -> str:
    """Serialize non-secret gateway response metadata for audit logging."""
    safe = {
        k: v
        for k, v in payload.items()
        if "secret" not in str(k).lower() and "signature" not in str(k).lower()
    }
    return json.dumps(safe, default=str)
