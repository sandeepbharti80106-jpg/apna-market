"""Phase 9 tests for reports, analytics, customer management, and security hardening."""

from decimal import Decimal
import hashlib
import hmac

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.models.category import Category
from app.models.product import Product
from app.models.user import Address, User


def test_reports_analytics_and_customer_deactivation(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify dashboard KPIs, daily/monthly reports, best sellers, and customer deactivation."""
    # Register two customers
    for idx in (1, 2):
        client.post(
            "/api/auth/register",
            json={
                "full_name": f"Customer {idx}",
                "email": f"rep{idx}@example.com",
                "mobile_number": f"977777770{idx}",
                "password": "Password123",
                "confirm_password": "Password123",
            },
        )

    cust1_login = client.post(
        "/api/auth/login",
        json={"email": "rep1@example.com", "password": "Password123"},
    )
    cust1_headers = {"Authorization": f"Bearer {cust1_login.json()['access_token']}"}
    user1 = db_session.query(User).filter(User.email == "rep1@example.com").first()

    addr = Address(
        user_id=user1.id,
        full_name="Customer 1",
        mobile_number="9777777701",
        address_line1="12 Lake Road",
        city="Jaipur",
        state="Rajasthan",
        pincode="302001",
        is_default=True,
    )
    cat = Category(name="Gift", slug="gift", display_order=3, is_active=True)
    db_session.add_all([addr, cat])
    db_session.flush()

    p1 = Product(
        category_id=cat.id,
        name="Festive Brass Lamp",
        slug="festive-brass-lamp",
        sku="GFT-LAMP-1",
        original_price=Decimal("700.00"),
        discounted_price=Decimal("550.00"),
        stock_quantity=12,
        is_active=True,
    )
    db_session.add(p1)
    db_session.commit()
    db_session.refresh(addr)
    db_session.refresh(p1)

    # Place one valid order (550.00 >= 499 => free shipping => 550.00) and one cancelled order
    client.post("/api/cart/items", json={"product_id": p1.id, "quantity": 1}, headers=cust1_headers)
    ord_ok = client.post(
        "/api/orders/checkout",
        json={"address_id": addr.id, "payment_method": "cod"},
        headers=cust1_headers,
    )
    assert ord_ok.status_code == 201

    client.post("/api/cart/items", json={"product_id": p1.id, "quantity": 1}, headers=cust1_headers)
    ord_cancel = client.post(
        "/api/orders/checkout",
        json={"address_id": addr.id, "payment_method": "cod"},
        headers=cust1_headers,
    ).json()
    client.post(
        f"/api/orders/{ord_cancel['id']}/cancel",
        json={"reason": "Test cancel"},
        headers=cust1_headers,
    )

    # Admin inspects dashboard & reports
    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    dash = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert dash["total_orders"] == 2
    assert Decimal(dash["total_revenue"]) == Decimal("550.00")
    assert dash["best_sellers"][0]["product_name"] == "Festive Brass Lamp"
    assert dash["best_sellers"][0]["units_sold"] == 1

    rep = client.get("/api/admin/reports/summary?days=30", headers=admin_headers).json()
    assert Decimal(rep["total_revenue"]) == Decimal("550.00")
    assert rep["cancelled_orders"] == 1
    assert rep["customer_stats"]["total_customers"] == 2
    assert len(rep["daily_sales"]) == 1
    assert len(rep["monthly_sales"]) == 1

    # Admin deactivates customer 1 -> immediate token & login block
    deact = client.patch(
        f"/api/admin/customers/{user1.id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    blocked_token = client.get("/api/auth/me", headers=cust1_headers)
    assert blocked_token.status_code == 401

    blocked_login = client.post(
        "/api/auth/login",
        json={"email": "rep1@example.com", "password": "Password123"},
    )
    assert blocked_login.status_code == 403


def test_security_csrf_rejection_webhook_and_no_secret_leaks(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    """Verify missing CSRF header blocks cookie mutations, webhook verifies HMAC, and secrets never leak."""
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "whsec_test_999")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_secret_must_never_leak")

    # Cookie-based login
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Sec Tester",
            "email": "sec@example.com",
            "mobile_number": "9666666666",
            "password": "SecPassword1",
            "confirm_password": "SecPassword1",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "sec@example.com", "password": "SecPassword1"},
    )
    csrf = login.json()["csrf_token"]

    # Cookie-authenticated POST without X-CSRF-Token is rejected 403
    no_csrf = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Sec Tester",
            "mobile_number": "9666666666",
            "address_line1": "10 Main St",
            "city": "Delhi",
            "state": "Delhi",
            "pincode": "110001",
        },
    )
    assert no_csrf.status_code == 403

    # With valid X-CSRF-Token succeeds
    with_csrf = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Sec Tester",
            "mobile_number": "9666666666",
            "address_line1": "10 Main St",
            "city": "Delhi",
            "state": "Delhi",
            "pincode": "110001",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert with_csrf.status_code == 201

    # Webhook signature check
    payload = b'{"event":"payment.captured"}'
    bad_wh = client.post(
        "/api/payments/razorpay/webhook",
        content=payload,
        headers={"X-Razorpay-Signature": "invalid"},
    )
    assert bad_wh.status_code == 400

    valid_wh_sig = hmac.new(b"whsec_test_999", payload, hashlib.sha256).hexdigest()
    good_wh = client.post(
        "/api/payments/razorpay/webhook",
        content=payload,
        headers={"X-Razorpay-Signature": valid_wh_sig},
    )
    assert good_wh.status_code == 200

    # Ensure secrets are never leaked in HTML pages
    home = client.get("/")
    assert "rzp_secret_must_never_leak" not in home.text
    assert settings.SECRET_KEY not in home.text

    # Production config rejects weak default secrets
    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="production", SECRET_KEY="weak", CSRF_SECRET_KEY="weak")
