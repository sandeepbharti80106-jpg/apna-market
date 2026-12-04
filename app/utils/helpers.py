"""Shared helper utilities for slugs, SKUs, order numbers, formatting, and redirects."""

from decimal import Decimal
import re
import secrets
from datetime import datetime, timezone


def slugify(text: str) -> str:
    """Convert text into a URL-safe lowercase slug."""
    cleaned = text.strip().lower()
    cleaned = re.sub(r"[^a-z0-9\s-]", "", cleaned)
    cleaned = re.sub(r"[\s_-]+", "-", cleaned).strip("-")
    return cleaned or f"item-{secrets.token_hex(3)}"


def generate_sku(prefix: str = "AM") -> str:
    """Generate a unique uppercase product SKU."""
    clean_prefix = re.sub(r"[^A-Z0-9]", "", prefix.upper())[:6] or "AM"
    return f"{clean_prefix}-{secrets.token_hex(3).upper()}"


def generate_order_number() -> str:
    """Generate a readable unique order number like AM-20261203-A1B2C3."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(3).upper()
    return f"AM-{date_part}-{rand_part}"


def format_inr(amount: Decimal | int | float) -> str:
    """Format monetary amount in INR cleanly."""
    val = Decimal(str(amount)).quantize(Decimal("0.01"))
    if val == val.to_integral_value():
        return f"₹{int(val):,}"
    return f"₹{val:,.2f}"


def safe_redirect_target(next_url: str | None, default: str = "/") -> str:
    """Allow only relative internal redirects to prevent open-redirect vulnerabilities."""
    if not next_url:
        return default
    candidate = next_url.strip()
    if candidate.startswith("/") and not candidate.startswith("//") and "\\" not in candidate:
        return candidate
    return default
