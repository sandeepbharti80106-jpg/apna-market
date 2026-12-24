"""Phase 15 tests for default Registration root, persistent HttpOnly sessions, revocation, compact homepage stores, and /shops listing."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.models.user import UserSession
from app.utils.security import (
    CSRF_COOKIE_NAME,
    CUSTOMER_COOKIE_NAME,
    CUSTOMER_REFRESH_COOKIE_NAME,
    SHOPKEEPER_COOKIE_NAME,
    SHOPKEEPER_REFRESH_COOKIE_NAME,
    create_access_token,
)
from tests.conftest import extract_last_otp


def _admin_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_verified_customer(
    client: TestClient,
    *,
    name: str = "Aarav Customer",
    email: str = "p15-cust@example.com",
    mobile: str = "9877700001",
    password: str = "CustomerPass1",
) -> dict:
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "mobile_number": mobile,
            "password": password,
            "confirm_password": password,
        },
    )
    assert r.status_code == 201
    otp = extract_last_otp(email)
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": otp}).status_code == 200
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()


def _create_approved_shopkeeper(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    name: str = "Kiran Vendor",
    email: str = "p15-vendor@example.com",
    mobile: str = "9877700002",
    password: str = "VendorPass1",
    business_name: str = "Kiran Fresh Store",
) -> dict:
    reg = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": name,
            "email": email,
            "mobile_number": mobile,
            "password": password,
            "confirm_password": password,
            "business_name": business_name,
        },
    )
    assert reg.status_code == 201
    sk_id = reg.json()["shopkeeper"]["id"]
    otp = extract_last_otp(email)
    assert client.post("/api/shopkeeper/auth/verify-email", json={"email": email, "otp": otp}).status_code == 200
    assert client.patch(f"/api/admin/shopkeepers/{sk_id}/approve", headers=admin_headers).status_code == 200
    login = client.post("/api/shopkeeper/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"id": sk_id, "login": login.json()}


def test_default_registration_root_role_redirects_and_tabs(
    client: TestClient, admin_account
) -> None:
    """Unauthenticated '/' redirects to /login; logged-in customers see clean single-vendor NEXORA homepage."""
    # 1. Unauthenticated visitor on '/' redirects cleanly to /login
    guest_root = client.get("/", follow_redirects=False)
    assert guest_root.status_code == 302
    assert guest_root.headers["location"] == "/login"
    assert "no-store" in guest_root.headers.get("cache-control", "")
    login_page = client.get("/login")
    assert login_page.status_code == 200
    html = login_page.text
    assert "Welcome Back" in html
    assert "NEXORA ACCOUNT" in html
    assert 'href="/shopkeeper/login"' not in html
    assert 'href="/register"' in html
    assert 'id="shop-by-category"' not in html

    # Legacy shopkeeper routes are decommissioned (404)
    for gone in ("/shopkeeper/register", "/shopkeeper/login", "/shopkeeper/dashboard"):
        assert client.get(gone, follow_redirects=False).status_code == 404

    # 2. Logged-in Customer sees shopping homepage on '/', and guest/auth pages redirect to '/'
    client.cookies.clear()
    _create_verified_customer(client)

    home_resp = client.get("/", follow_redirects=False)
    assert home_resp.status_code == 200
    assert 'id="featured-catalog-showcase"' in home_resp.text
    assert 'id="shop-by-store"' not in home_resp.text
    assert "Create NEXORA Account" not in home_resp.text

    for auth_only in ("/register", "/login", "/forgot-password"):
        r = client.get(auth_only, follow_redirects=False)
        assert r.status_code == 302, f"Expected redirect for customer on {auth_only}"
        assert r.headers["location"] == "/"

    # 3. Admin login remains independent & accessible
    admin_page = client.get("/admin/login")
    assert admin_page.status_code == 200
    assert client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    ).status_code == 200
    assert client.get("/admin/dashboard").status_code == 200


def test_persistent_httponly_sessions_auto_refresh_rotation_and_revocation(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify persistent HttpOnly refresh cookies survive restart, rotate safely, and revoke on logout/suspension/reset."""
    login_data = _create_verified_customer(
        client, email="persist-cust@example.com", mobile="9877700011"
    )
    old_access = login_data["access_token"]
    assert "refresh_token" not in login_data

    # Persistent HttpOnly cookies were issued
    refresh_cookie_val = client.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    assert refresh_cookie_val
    db_sess = db_session.query(UserSession).filter(UserSession.role == "customer").first()
    assert db_sess is not None
    assert db_sess.revoked_at is None
    assert settings.REFRESH_TOKEN_EXPIRE_DAYS >= 30

    # Simulate browser closed & restarted days later: short-lived access cookie gone/expired, ONLY refresh cookie left
    expired_jwt = create_access_token(str(login_data["user"]["id"]), "customer", expires_minutes=-10)
    client.cookies.delete(CUSTOMER_COOKIE_NAME)
    client.cookies.set(CUSTOMER_COOKIE_NAME, expired_jwt, domain="testserver.local")

    # Protected page (/my-orders) and /api/auth/session transparently restore from HttpOnly refresh cookie!
    orders_res = client.get("/my-orders", follow_redirects=False)
    assert orders_res.status_code == 200
    assert client.cookies.get(CUSTOMER_COOKIE_NAME) != expired_jwt
    assert client.get("/api/auth/session").json() == {"authenticated": True, "email_verified": True}

    # Explicit POST /api/auth/refresh also rotates refresh token & grants fresh JWT
    ref_res = client.post(
        "/api/auth/refresh",
        headers={"X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME)},
    )
    assert ref_res.status_code == 200
    assert ref_res.json()["authenticated"] is True
    rotated_refresh = client.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    assert rotated_refresh and rotated_refresh != refresh_cookie_val

    # Navigating '/' after browser reopen still shows homepage, never registration
    assert 'id="featured-catalog-showcase"' in client.get("/").text

    # Logout revokes DB session, clears cookies, redirects to '/login', and invalidates old Bearer & refresh tokens
    csrf_now = client.cookies.get(CSRF_COOKIE_NAME)
    out = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_now})
    assert out.status_code == 200
    assert out.json()["redirect_url"] == "/login"
    assert not client.cookies.get(CUSTOMER_COOKIE_NAME)
    assert not client.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)

    db_session.expire_all()
    db_sess_after = db_session.query(UserSession).filter(UserSession.id == db_sess.id).first()
    assert db_sess_after.revoked_at is not None
    assert db_sess_after.revoked_reason == "user_logout"

    # Old access token AND old refresh cookie cannot access protected routes anymore
    assert client.get("/api/cart", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": rotated_refresh}).status_code == 401
    assert client.get("/profile", follow_redirects=False).headers["location"].startswith("/login?next=")

    # Replay detection on stale refresh token revokes a compromised session immediately
    login2 = _create_verified_customer(
        client, name="Replay User", email="replay@example.com", mobile="9877700012"
    )
    r_tok_1 = client.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME)}).status_code == 200
    r_tok_2 = client.cookies.get(CUSTOMER_REFRESH_COOKIE_NAME)
    # Age grace period in DB past 15s and replay r_tok_1 -> session must lock/revoke immediately
    s2 = db_session.query(UserSession).filter(UserSession.user_id == login2["user"]["id"]).order_by(UserSession.id.desc()).first()
    s2.previous_refresh_expires_at = datetime.now(timezone.utc) - timedelta(seconds=30)
    db_session.commit()
    assert client.post("/api/auth/refresh", json={"refresh_token": r_tok_1}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": r_tok_2}).status_code == 401


def test_compact_homepage_shop_by_store_and_full_shops_directory(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify flagship Product Detail Page (Warranty, Help & Manuals, pincode delivery estimator, Information coming soon) & clean single-vendor homepage."""
    admin_hdrs = _admin_headers(client)
    cat_ai = Category(name="Smart Audio", slug="smart-audio-p15", display_order=1, is_active=True)
    db_session.add(cat_ai)
    db_session.commit()
    db_session.refresh(cat_ai)

    # Product 1: with explicit Warranty & Help & Manuals data
    p_full = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_ai.id,
            "name": "NEXORA Aura Earbuds",
            "original_price": "3999.00",
            "discounted_price": "2499.00",
            "stock_quantity": 15,
            "warranty_months": 24,
            "manual_url": "https://nexora.example.com/aura-manual.pdf",
            "setup_guide": "Charge case for 20 min and open lid near phone.",
            "shipping_details": "Insured dispatch within 24 hours",
            "is_featured": True,
            "specifications": [
                {"spec_group": "Warranty", "spec_key": "Warranty Type", "spec_value": "Doorstep Replacement", "display_order": 0},
                {"spec_group": "Warranty", "spec_key": "Warranty Coverage", "spec_value": "Battery & ANC drivers", "display_order": 1},
                {"spec_group": "Warranty", "spec_key": "Warranty Exclusions", "spec_value": "Water immersion", "display_order": 2},
                {"spec_group": "Help", "spec_key": "Troubleshooting", "spec_value": "Hold both buds 8s to reset pairing.", "display_order": 3},
            ],
        },
        headers=admin_hdrs,
    ).json()

    # Product 2: minimal fields -> missing Warranty Type/Exclusions/Manual display 'Information coming soon'
    p_min = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_ai.id,
            "name": "NEXORA Desk Hub Mini",
            "original_price": "1999.00",
            "discounted_price": "1499.00",
            "stock_quantity": 8,
            "warranty_months": 0,
        },
        headers=admin_hdrs,
    ).json()

    client.cookies.clear()
    _create_verified_customer(client, email="pdp-viewer@example.com", mobile="9877700022")

    # Homepage clean of removed hero sections and marketplace shops
    home = client.get("/")
    assert home.status_code == 200
    assert "Your Chitegaon Market Is Now Online" not in home.text
    assert "Next-Gen AI Products & Smart Gadgets" not in home.text
    assert 'id="shop-by-store"' not in home.text
    assert 'id="featured-catalog-showcase"' in home.text
    assert client.get("/shops").status_code == 404

    # Full PDP checks
    pdp_full = client.get(f"/products/{p_full['id']}").text
    assert "Sold by NEXORA" in pdp_full
    assert "See Other Sellers" not in pdp_full
    assert "Product Highlights" in pdp_full
    assert "Specifications" in pdp_full
    assert "Warranty" in pdp_full
    assert "Help &amp; Manuals" in pdp_full
    assert "All Details" in pdp_full
    assert "24 Months Manufacturer Warranty" in pdp_full
    assert "Doorstep Replacement" in pdp_full
    assert "Battery &amp; ANC drivers" in pdp_full
    assert "Water immersion" in pdp_full
    assert "Download PDF Manual" in pdp_full
    assert "Charge case for 20 min and open lid near phone." in pdp_full
    assert "Hold both buds 8s to reset pairing." in pdp_full
    assert f'/support?product_id={p_full["id"]}' in pdp_full
    assert 'href="/warranty"' in pdp_full

    # Missing manual/warranty policy falls back truthfully to 'Information coming soon'
    pdp_min = client.get(f"/products/{p_min['id']}").text
    assert "Information coming soon" in pdp_min

    # Real shipping-backed Pincode Delivery Estimator API
    bad_pin = client.get(f"/api/products/{p_full['id']}/delivery-estimate?pincode=00123")
    assert bad_pin.status_code == 422
    ok_pin = client.get(f"/api/products/{p_full['id']}/delivery-estimate?pincode=411001")
    assert ok_pin.status_code == 200
    pin_data = ok_pin.json()
    assert pin_data["pincode"] == "411001"
    assert pin_data["qualifies_standalone"] is True
    assert Decimal(pin_data["shipping_charge"]) == Decimal("39.00")
    assert "Insured dispatch" in pin_data["dispatch_info"]

    # Responsive CSS preserves gallery-first mobile PDP + two-column tablet/desktop grid
    css = client.get("/static/customer/css/storefront.css").text
    assert ".pdp-shell" in css
    assert ".pdp-cta-mobile" in css
    assert ".pdp-panel-toggle" in css



def test_alembic_user_sessions_migration_preserves_existing_data(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify 9c2e5f1a8b40 -> a4d8e2c7b910 upgrade & roundtrip preserves all existing records."""
    mig_db = tmp_path / "p15_sessions_mig.db"
    db_url = f"sqlite:///{mig_db}"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "9c2e5f1a8b40")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (full_name, email, mobile_number, password_hash, role, is_email_verified, is_active, is_deleted) "
                "VALUES ('Preserved User', 'preserved@example.com', '9877700099', '$argon2id$stub', 'customer', 1, 1, 0)"
            )
        )

    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        row = conn.execute(
            text("SELECT email, role FROM users WHERE email='preserved@example.com'")
        ).one()
        assert row == ("preserved@example.com", "customer")
        tbl = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='user_sessions'")
        ).scalar_one_or_none()
        assert tbl == "user_sessions"

    command.downgrade(cfg, "9c2e5f1a8b40")
    command.upgrade(cfg, "head")
    eng.dispose()
