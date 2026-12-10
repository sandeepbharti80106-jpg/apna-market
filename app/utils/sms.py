"""Mobile SMS notification service for delivery confirmation OTPs."""

from dataclasses import dataclass
import logging

import httpx

from app.config import settings

logger = logging.getLogger("apna_market.sms")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@dataclass
class SentSmsRecord:
    to_mobile: str
    message: str


class SmsOutbox:
    """In-memory SMS capture for local development inspection and automated tests."""

    def __init__(self) -> None:
        self.messages: list[SentSmsRecord] = []

    def clear(self) -> None:
        self.messages.clear()

    def add(self, record: SentSmsRecord) -> None:
        self.messages.append(record)
        if len(self.messages) > 200:
            self.messages.pop(0)


sms_outbox = SmsOutbox()


def mask_mobile_number(mobile: str) -> str:
    """Mask all but the last 4 digits of a mobile number."""
    cleaned = (mobile or "").strip()
    if len(cleaned) <= 4:
        return "****"
    return "*" * (len(cleaned) - 4) + cleaned[-4:]


def dispatch_sms(to_mobile: str, message: str) -> bool:
    """Send SMS via configured backend ('console' in dev or 'webhook' in production)."""
    record = SentSmsRecord(to_mobile=to_mobile, message=message)
    sms_outbox.add(record)

    backend = settings.SMS_BACKEND.strip().lower()
    if backend != "webhook":
        logger.info("[SMS:%s] To=%s | Message=%s", backend, mask_mobile_number(to_mobile), message)
        return True

    webhook_url = settings.SMS_WEBHOOK_URL.strip()
    if not webhook_url:
        logger.warning("SMS_WEBHOOK_URL is not configured; falling back to outbox log.")
        return False

    headers = {"Content-Type": "application/json"}
    if settings.SMS_API_KEY.strip():
        headers["Authorization"] = f"Bearer {settings.SMS_API_KEY.strip()}"

    try:
        resp = httpx.post(
            webhook_url,
            json={"to": to_mobile, "message": message},
            headers=headers,
            timeout=10.0,
        )
        return 200 <= resp.status_code < 300
    except Exception as exc:  # pragma: no cover - external SMS gateway network path
        logger.error("Failed to dispatch SMS to %s: %s", mask_mobile_number(to_mobile), exc)
        return False
