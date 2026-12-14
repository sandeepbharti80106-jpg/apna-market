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


_CATEGORY_VISUAL_RULES: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
    (("grocery", "kirana", "staple", "ration"), "linear-gradient(135deg, #22c55e, #059669)", "rgba(16, 185, 129, 0.30)", "grocery"),
    (("hardware", "tool", "repair", "plumb", "paint", "electrical"), "linear-gradient(135deg, #3b82f6, #1d4ed8)", "rgba(37, 99, 235, 0.30)", "hardware"),
    (("gift", "present", "hamper", "toy", "celebrat"), "linear-gradient(135deg, #fb7185, #db2777)", "rgba(219, 39, 119, 0.30)", "gift"),
    (("dairy", "milk", "paneer", "curd", "butter"), "linear-gradient(135deg, #38bdf8, #0284c7)", "rgba(2, 132, 199, 0.30)", "dairy"),
    (("fruit", "veg", "produce", "fresh"), "linear-gradient(135deg, #f87171, #e11d48)", "rgba(225, 29, 72, 0.30)", "fruits"),
    (("food", "snack", "bakery", "sweet", "meal", "beverage"), "linear-gradient(135deg, #fb923c, #ea580c)", "rgba(234, 88, 12, 0.30)", "food"),
    (("medical", "pharma", "medicine", "health", "wellness"), "linear-gradient(135deg, #a78bfa, #7c3aed)", "rgba(124, 58, 237, 0.30)", "medical"),
    (("fashion", "cloth", "apparel", "garment", "wear"), "linear-gradient(135deg, #e879f9, #c026d3)", "rgba(192, 38, 211, 0.30)", "fashion"),
    (("electronic", "mobile", "phone", "gadget", "appliance"), "linear-gradient(135deg, #2dd4bf, #0d9488)", "rgba(13, 148, 136, 0.30)", "electronics"),
)

_FALLBACK_VISUALS: tuple[tuple[str, str], ...] = (
    ("linear-gradient(135deg, #22c55e, #059669)", "rgba(16, 185, 129, 0.30)"),
    ("linear-gradient(135deg, #3b82f6, #1d4ed8)", "rgba(37, 99, 235, 0.30)"),
    ("linear-gradient(135deg, #fb7185, #db2777)", "rgba(219, 39, 119, 0.30)"),
    ("linear-gradient(135deg, #fb923c, #ea580c)", "rgba(234, 88, 12, 0.30)"),
    ("linear-gradient(135deg, #a78bfa, #7c3aed)", "rgba(124, 58, 237, 0.30)"),
    ("linear-gradient(135deg, #2dd4bf, #0d9488)", "rgba(13, 148, 136, 0.30)"),
)


def get_category_visual(name: str, slug: str = "", index: int = 0) -> dict[str, str]:
    """Return gradient colors and icon key for a storefront category tile."""
    haystack = f"{slug} {name}".lower()
    for keywords, bg, shadow, icon in _CATEGORY_VISUAL_RULES:
        if any(kw in haystack for kw in keywords):
            return {"bg": bg, "shadow": shadow, "icon": icon}
    bg, shadow = _FALLBACK_VISUALS[index % len(_FALLBACK_VISUALS)]
    return {"bg": bg, "shadow": shadow, "icon": "default"}
