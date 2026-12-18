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

    # Place one valid order (550.00 > 350 => ₹39 shipping => 589.00) and one cancelled order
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
    assert Decimal(dash["total_revenue"]) == Decimal("589.00")
    assert dash["best_sellers"][0]["product_name"] == "Festive Brass Lamp"
    assert dash["best_sellers"][0]["units_sold"] == 1

    rep = client.get("/api/admin/reports/summary?days=30", headers=admin_headers).json()
    assert Decimal(rep["total_revenue"]) == Decimal("589.00")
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


def test_dashboard_and_reports_separate_shipping_revenue_without_double_counting(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify Total Shipping Charges, Product Revenue, COD, Razorpay, cancelled, and refunded order scopes."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_analytics_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_analytics_secret")

    counter = {"n": 0}

    def fake_rzp_create(*, amount_paise: int, receipt: str, notes=None):
        counter["n"] += 1
        return {"id": f"order_analytics_{counter['n']}", "amount": amount_paise, "currency": "INR"}

    monkeypatch.setattr("app.services.order_service.create_razorpay_gateway_order", fake_rzp_create)

    client.post(
        "/api/auth/register",
        json={
            "full_name": "Analytics Buyer",
            "email": "analytics@example.com",
            "mobile_number": "9654321098",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "analytics@example.com", "password": "Password123"},
    )
    cust_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    user = db_session.query(User).filter(User.email == "analytics@example.com").first()

    addr = Address(
        user_id=user.id,
        full_name="Analytics Buyer",
        mobile_number="9654321098",
        address_line1="18 MG Road",
        city="Pune",
        state="Maharashtra",
        pincode="411001",
        is_default=True,
    )
    cat = Category(name="Hardware", slug="hardware-analytics", display_order=1, is_active=True)
    db_session.add_all([addr, cat])
    db_session.flush()

    p_120 = Product(
        category_id=cat.id,
        name="Hammer 120",
        slug="hammer-120",
        sku="ANL-120",
        original_price=Decimal("150.00"),
        discounted_price=Decimal("120.00"),
        stock_quantity=20,
        is_active=True,
    )
    p_400 = Product(
        category_id=cat.id,
        name="Drill 400",
        slug="drill-400",
        sku="ANL-400",
        original_price=Decimal("500.00"),
        discounted_price=Decimal("400.00"),
        stock_quantity=20,
        is_active=True,
    )
    db_session.add_all([p_120, p_400])
    db_session.commit()
    db_session.refresh(addr)
    db_session.refresh(p_120)
    db_session.refresh(p_400)

    # 1. Active COD order: subtotal=120, shipping=9, total=129
    client.post("/api/cart/items", json={"product_id": p_120.id, "quantity": 1}, headers=cust_headers)
    cod_active = client.post(
        "/api/orders/checkout",
        json={"address_id": addr.id, "payment_method": "cod"},
        headers=cust_headers,
    )
    assert cod_active.status_code == 201

    # 2. Paid Razorpay order: subtotal=400, shipping=39, total=439
    client.post("/api/cart/items", json={"product_id": p_400.id, "quantity": 1}, headers=cust_headers)
    rzp_init = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": addr.id},
        headers=cust_headers,
    ).json()
    sig_ok = hmac.new(
        b"rzp_test_analytics_secret",
        f"{rzp_init['razorpay_order_id']}|pay_ok_1".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    rzp_verify = client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": rzp_init["order_id"],
            "razorpay_order_id": rzp_init["razorpay_order_id"],
            "razorpay_payment_id": "pay_ok_1",
            "razorpay_signature": sig_ok,
        },
        headers=cust_headers,
    )
    assert rzp_verify.status_code == 200

    # 3. Cancelled COD order (subtotal=240, shipping=19) must NOT inflate product or shipping revenue
    client.post("/api/cart/items", json={"product_id": p_120.id, "quantity": 2}, headers=cust_headers)
    cod_cancel = client.post(
        "/api/orders/checkout",
        json={"address_id": addr.id, "payment_method": "cod"},
        headers=cust_headers,
    ).json()
    client.post(
        f"/api/orders/{cod_cancel['id']}/cancel",
        json={"reason": "Customer changed mind"},
        headers=cust_headers,
    )

    # 4. Refunded Razorpay order (paid then cancelled -> payment_status='refunded') must NOT inflate revenue
    client.post("/api/cart/items", json={"product_id": p_120.id, "quantity": 1}, headers=cust_headers)
    rzp_ref_init = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": addr.id},
        headers=cust_headers,
    ).json()
    sig_ref = hmac.new(
        b"rzp_test_analytics_secret",
        f"{rzp_ref_init['razorpay_order_id']}|pay_ref_2".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": rzp_ref_init["order_id"],
            "razorpay_order_id": rzp_ref_init["razorpay_order_id"],
            "razorpay_payment_id": "pay_ref_2",
            "razorpay_signature": sig_ref,
        },
        headers=cust_headers,
    )
    ref_cancel = client.post(
        f"/api/orders/{rzp_ref_init['order_id']}/cancel",
        json={"reason": "Refund requested"},
        headers=cust_headers,
    )
    assert ref_cancel.status_code == 200
    assert ref_cancel.json()["payment_status"] == "refunded"

    # Admin inspects dashboard & reports APIs and HTML pages
    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    dash = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert Decimal(dash["product_revenue"]) == Decimal("520.00")
    assert Decimal(dash["total_shipping_charges"]) == Decimal("48.00")
    assert Decimal(dash["total_collected"]) == Decimal("568.00")
    assert Decimal(dash["total_revenue"]) == Decimal("568.00")

    rep = client.get("/api/admin/reports/summary?days=30", headers=admin_headers).json()
    assert Decimal(rep["product_revenue"]) == Decimal("520.00")
    assert Decimal(rep["total_shipping_charges"]) == Decimal("48.00")
    assert Decimal(rep["total_collected"]) == Decimal("568.00")
    assert Decimal(rep["total_revenue"]) == Decimal("568.00")
    assert Decimal(rep["daily_sales"][0]["product_revenue"]) == Decimal("520.00")
    assert Decimal(rep["daily_sales"][0]["shipping_charges"]) == Decimal("48.00")
    assert Decimal(rep["daily_sales"][0]["revenue"]) == Decimal("568.00")

    dash_html = client.get("/admin/dashboard").text
    assert "Total Shipping Charges" in dash_html
    assert "₹48" in dash_html
    assert "₹568" in dash_html
    assert "Products: ₹520" in dash_html

    rep_html = client.get("/admin/reports").text
    assert "Total Shipping Charges" in rep_html
    assert "Product Revenue" in rep_html
    assert "₹520" in rep_html
    assert "₹48" in rep_html
    assert "₹568" in rep_html
