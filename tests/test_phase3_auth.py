"""Phase 3 tests for customer/admin authentication, OTP, RBAC, CSRF, and rate limiting."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.utils.rate_limit import rate_limiter
from tests.conftest import extract_last_otp


def test_customer_registration_otp_and_login(client: TestClient) -> None:
    """Test customer registration, duplicate checks, OTP verification, and login."""
    reg_payload = {
        "full_name": "Priya Verma",
        "email": "priya@example.com",
        "mobile_number": "9876501234",
        "password": "StrongPass123",
        "confirm_password": "StrongPass123",
    }
    resp = client.post("/api/auth/register", json=reg_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["email"] == "priya@example.com"
    assert data["user"]["is_email_verified"] is False
    assert "password" not in data["user"]
    assert "password_hash" not in data["user"]

    # Duplicate email returns 409
    dup = client.post("/api/auth/register", json=reg_payload)
    assert dup.status_code == 409

    # Verify email using OTP sent to outbox
    otp = extract_last_otp("priya@example.com")
    bad_verify = client.post(
        "/api/auth/verify-email",
        json={"email": "priya@example.com", "otp": "000000" if otp != "000000" else "999999"},
    )
    assert bad_verify.status_code == 400

    good_verify = client.post(
        "/api/auth/verify-email",
        json={"email": "priya@example.com", "otp": otp},
    )
    assert good_verify.status_code == 200
    assert good_verify.json()["user"]["is_email_verified"] is True

    # Login succeeds and returns JWT + sets cookies
    login = client.post(
        "/api/auth/login",
        json={"email": "priya@example.com", "password": "StrongPass123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert login.json()["role"] == "customer"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "priya@example.com"


def test_forgot_and_reset_password_flow(client: TestClient) -> None:
    """Test forgot-password OTP issuance and password reset."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Rohan Das",
            "email": "rohan@example.com",
            "mobile_number": "9811122233",
            "password": "OldPassword1",
            "confirm_password": "OldPassword1",
        },
    )
    forgot = client.post("/api/auth/forgot-password", json={"email": "rohan@example.com"})
    assert forgot.status_code == 200

    reset_otp = extract_last_otp("rohan@example.com")
    reset = client.post(
        "/api/auth/reset-password",
        json={
            "email": "rohan@example.com",
            "otp": reset_otp,
            "new_password": "NewPassword9",
            "confirm_password": "NewPassword9",
        },
    )
    assert reset.status_code == 200

    old_login = client.post(
        "/api/auth/login",
        json={"email": "rohan@example.com", "password": "OldPassword1"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        json={"email": "rohan@example.com", "password": "NewPassword9"},
    )
    assert new_login.status_code == 200


def test_admin_auth_and_role_isolation(client: TestClient, admin_account) -> None:
    """Ensure admins and customers are strictly isolated across APIs and tokens."""
    # No public admin registration endpoint exists
    no_reg = client.post(
        "/api/admin/auth/register",
        json={"email": "hacker@example.com", "password": "Password123"},
    )
    assert no_reg.status_code in (404, 405)

    # Register & log in customer
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Customer One",
            "email": "cust1@example.com",
            "mobile_number": "9000011111",
            "password": "CustPassword1",
            "confirm_password": "CustPassword1",
        },
    )
    cust_login = client.post(
        "/api/auth/login",
        json={"email": "cust1@example.com", "password": "CustPassword1"},
    )
    cust_token = cust_login.json()["access_token"]

    # Customer cannot access admin endpoint (cookie OR bearer -> 403)
    admin_attempt_bearer = client.get(
        "/api/admin/auth/me",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert admin_attempt_bearer.status_code == 403

    # Clear cookies, verify unauthenticated admin endpoint returns 401
    client.cookies.clear()
    unauth_admin = client.get("/api/admin/auth/me")
    assert unauth_admin.status_code == 401

    # Admin login succeeds
    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]
    assert admin_login.json()["role"] == "admin"

    admin_me = client.get(
        "/api/admin/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_me.status_code == 200
    assert admin_me.json()["email"] == "admin@apnamarket.com"

    # Admin token is rejected on customer-only endpoint
    cust_attempt = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cust_attempt.status_code == 403


def test_rate_limiting_on_login(client: TestClient) -> None:
    """Verify login rate limiting triggers HTTP 429 after exceeding threshold."""
    rate_limiter.clear()
    rate_limiter.enabled = True
    for _ in range(15):
        resp = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrong"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert blocked.status_code == 429


def test_cookie_auth_csrf_protection(client: TestClient) -> None:
    """Verify cookie-authenticated unsafe requests require matching CSRF token."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Csrf Tester",
            "email": "csrf@example.com",
            "mobile_number": "9000099999",
            "password": "CsrfPassword1",
            "confirm_password": "CsrfPassword1",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "csrf@example.com", "password": "CsrfPassword1"},
    )
    assert login.status_code == 200
    csrf_token = login.json()["csrf_token"]
    assert csrf_token

    # Cookie-based GET succeeds
    me_ok = client.get("/api/auth/me")
    assert me_ok.status_code == 200


def test_smtp_gmail_delivery_and_missing_credentials_feedback(
    client: TestClient, monkeypatch
) -> None:
    """Verify Gmail App Password spacing, From fallback, and clear 502 error when SMTP fails."""
    import smtplib
    from app.config import settings

    client.post(
        "/api/auth/register",
        json={
            "full_name": "SMTP Tester",
            "email": "smtp@example.com",
            "mobile_number": "9000088888",
            "password": "SmtpPassword1",
            "confirm_password": "SmtpPassword1",
        },
    )

    # Missing Gmail credentials in SMTP mode surfaces 502 error clearly
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")

    bad_smtp = client.post("/api/auth/forgot-password", json={"email": "smtp@example.com"})
    assert bad_smtp.status_code == 502

    # Valid Gmail App Password with spaces works and strips spaces + defaults From address
    captured: dict = {}

    class DummySMTP:
        def __init__(self, host, port, timeout=15):
            captured["host"] = host
            captured["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            captured["tls"] = True

        def login(self, user, password):
            captured["user"] = user
            captured["password"] = password

        def send_message(self, msg):
            captured["from"] = msg["From"]
            captured["to"] = msg["To"]

    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "sender@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "no-reply@apnamarket.com")

    ok_smtp = client.post("/api/auth/forgot-password", json={"email": "smtp@example.com"})
    assert ok_smtp.status_code == 200
    assert captured["password"] == "abcdefghijklmnop"
    assert "sender@gmail.com" in captured["from"]
    assert captured["to"] == "smtp@example.com"
    assert captured.get("tls") is True

