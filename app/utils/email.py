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

    smtp_host = settings.SMTP_HOST.strip()
    smtp_username = settings.SMTP_USERNAME.strip()
    smtp_password = settings.SMTP_PASSWORD
    if "gmail" in smtp_host.lower():
        smtp_password = smtp_password.replace(" ", "")

    from_email = settings.SMTP_FROM_EMAIL.strip()
    if (not from_email or from_email == "no-reply@apnamarket.com") and smtp_username:
        from_email = smtp_username

    if not smtp_host or not from_email:
        logger.warning("SMTP settings incomplete (missing SMTP_HOST or SMTP_FROM_EMAIL).")
        return False

    if "gmail" in smtp_host.lower() and (not smtp_username or not smtp_password):
        logger.error("Gmail SMTP requires SMTP_USERNAME and a 16-character Gmail App Password in .env.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        if settings.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(smtp_host, settings.SMTP_PORT, timeout=15) as server:
                if smtp_username and smtp_password:
                    server.login(smtp_username, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if smtp_username and smtp_password:
                    server.login(smtp_username, smtp_password)
                server.send_message(msg)
        return True
    except smtplib.SMTPAuthenticationError as exc:  # pragma: no cover - network SMTP auth error
        logger.error("SMTP authentication failed for %s (verify Gmail 16-char App Password): %s", smtp_username, exc)
        return False
    except Exception as exc:  # pragma: no cover - network SMTP error path
        logger.error("Failed to send SMTP email to %s: %s", to_email, exc)
        return False
