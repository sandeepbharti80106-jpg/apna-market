"""Low-level SMTP and console email delivery backend."""

from email.message import EmailMessage
import logging
import smtplib
from dataclasses import dataclass

from app.config import settings

logger = logging.getLogger("apna_market.email")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@dataclass
class SentEmailRecord:
    to_email: str
    subject: str
    text_body: str
    html_body: str | None = None


class EmailOutbox:
    """In-memory capture of sent emails for development inspection and automated tests."""

    def __init__(self) -> None:
        self.messages: list[SentEmailRecord] = []

    def clear(self) -> None:
        self.messages.clear()

    def add(self, record: SentEmailRecord) -> None:
        self.messages.append(record)
        if len(self.messages) > 200:
            self.messages.pop(0)


email_outbox = EmailOutbox()


def dispatch_email(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> bool:
    """Send email via configured backend ('console' in dev or 'smtp' in production)."""
    record = SentEmailRecord(
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
    email_outbox.add(record)

    backend = settings.EMAIL_BACKEND.strip().lower()
    if backend != "smtp":
        logger.info("[EMAIL:%s] To=%s | Subject=%s | Body=%s", backend, to_email, subject, text_body)
        return True

    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
        logger.warning("SMTP settings incomplete; falling back to outbox log.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as exc:  # pragma: no cover - network SMTP error path
        logger.error("Failed to send SMTP email to %s: %s", to_email, exc)
        return False
