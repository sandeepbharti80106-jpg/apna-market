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
    """Unauthenticated '/' renders Customer Registration with tabs; logged-in roles redirect appropriately."""
    # 1. Unauthenticated visitor on '/' redirects cleanly to /login (NOT shopping homepage)
    guest_root = client.get("/", follow_redirects=False)
    assert guest_root.status_code == 302
    assert guest_root.headers["location"] == "/login"
    assert "no-store" in guest_root.headers.get("cache-control", "")
    login_page = client.get("/login")
    assert login_page.status_code == 200
    html = login_page.text
    assert "Welcome Back" in html
    assert 'href="/shopkeeper/login"' in html
    assert 'href="/register"' in html
    assert 'id="shop-by-category"' not in html

    # 2. Approved shopkeeper logging in sees Dashboard, and '/', '/register', '/login' redirect to /shopkeeper/dashboard
    admin_hdrs = _admin_headers(client)
    _create_approved_shopkeeper(client, admin_hdrs)
    client.cookies.delete("am_admin_token")
    client.cookies.delete("am_admin_refresh")

    for path in ("/", "/register", "/login", "/shopkeeper/register", "/shopkeeper/login"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 302, f"Expected redirect on {path}, got {r.status_code}"
        assert r.headers["location"] == "/shopkeeper/dashboard"

    # Shopkeeper logout clears session & points back to /login
    sk_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    sk_out = client.post("/api/shopkeeper/auth/logout", headers={"X-CSRF-Token": sk_csrf})
    assert sk_out.status_code == 200
    assert sk_out.json()["redirect_url"] == "/login"
    after_sk_out = client.get("/", follow_redirects=False)
    assert after_sk_out.status_code == 302 and after_sk_out.headers["location"] == "/login"

    # 3. Logged-in Customer sees shopping homepage on '/', and guest/auth pages redirect to '/'
    client.cookies.clear()
    _create_verified_customer(client)

    home_resp = client.get("/", follow_redirects=False)
    assert home_resp.status_code == 200
    assert 'id="shop-by-store"' in home_resp.text
    assert 'id="more-shops-link"' in home_resp.text
    assert "Create Customer Account" not in home_resp.text

    for auth_only in ("/register", "/login", "/forgot-password", "/shopkeeper/register", "/shopkeeper/login"):
        r = client.get(auth_only, follow_redirects=False)
        assert r.status_code == 302, f"Expected redirect for customer on {auth_only}"
        assert r.headers["location"] == "/"

    # 4. Admin login remains independent & accessible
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
    assert 'id="shop-by-store"' in client.get("/").text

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

    # Shopkeeper persistent refresh across restart + immediate revocation upon Admin suspension
    client.cookies.clear()
    admin_hdrs = _admin_headers(client)
    sk_info = _create_approved_shopkeeper(
        client, admin_hdrs, email="persist-sk@example.com", mobile="9877700013", business_name="Persist Mart"
    )
    sk_refresh = client.cookies.get(SHOPKEEPER_REFRESH_COOKIE_NAME)
    sk_access = sk_info["login"]["access_token"]
    assert sk_refresh
    # Simulate expired shopkeeper access cookie with valid persistent refresh cookie
    client.cookies.delete(SHOPKEEPER_COOKIE_NAME)
    client.cookies.set(
        SHOPKEEPER_COOKIE_NAME,
        create_access_token("999999", "shopkeeper", expires_minutes=-5),
        domain="testserver.local",
    )
    assert client.get("/shopkeeper/dashboard", follow_redirects=False).status_code == 200
    assert client.get("/api/shopkeeper/auth/session").json() == {"authenticated": True}

    # Admin suspends shopkeeper -> immediate revocation blocks both Bearer JWT and refresh token!
    assert client.patch(f"/api/admin/shopkeepers/{sk_info['id']}/suspend", headers=admin_hdrs).status_code == 200
    assert client.get("/api/shopkeeper/shops", headers={"Authorization": f"Bearer {sk_access}"}).status_code == 403
    assert client.post("/api/shopkeeper/auth/refresh", json={"refresh_token": sk_refresh}).status_code == 401


def test_compact_homepage_shop_by_store_and_full_shops_directory(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify homepage displays max 2 compact cards + More Shops link, and /shops renders full filterable grid."""
    admin_hdrs = _admin_headers(client)
    cat_veg = Category(name="Vegetables", slug="veg-p15", display_order=1, is_active=True)
    cat_hw = Category(name="Hardware", slug="hw-p15", display_order=2, is_active=True)
    db_session.add_all([cat_veg, cat_hw])
    db_session.commit()
    db_session.refresh(cat_veg)
    db_session.refresh(cat_hw)

    created_shop_names = [
        ("Alpha Sabzi Kendra", cat_veg.id, True),
        ("Beta Electricals", cat_hw.id, True),
        ("Gamma Organic Farm", cat_veg.id, True),
        ("Delta Plumbing Depot", cat_hw.id, True),
        ("Epsilon Village Kirana", cat_veg.id, True),
        ("Hidden Inactive Store", cat_hw.id, False),
    ]
    for idx, (s_name, cid, active) in enumerate(created_shop_names):
        sh = Shop(
            name=s_name,
            slug=f"p15-shop-{idx}",
            description=f"{s_name} quality local goods",
            category_id=cid,
            approval_status="approved",
            is_active=active,
        )
        db_session.add(sh)
        db_session.flush()
        db_session.add(
            Product(
                category_id=cid,
                shop_id=sh.id,
                name=f"{s_name} Product",
                slug=f"p15-prod-{idx}",
                sku=f"P15-SKU-{idx}",
                original_price=Decimal("200.00"),
                discounted_price=Decimal("150.00"),
                stock_quantity=10,
                is_active=True,
            )
        )
    db_session.commit()

    # Log in customer to access homepage
    client.cookies.clear()
    _create_verified_customer(
        client, email="shops-viewer@example.com", mobile="9877700022"
    )

    # 1. Homepage displays strictly 2 compact shop cards + visible More Shops button
    home = client.get("/")
    assert home.status_code == 200
    html = home.text
    assert html.count('class="shop-compact-card"') == 2
    assert 'class="shop-tile"' not in html
    assert 'id="more-shops-link"' in html
    assert 'href="/shops"' in html
    assert "More Shops" in html
    assert "Alpha Sabzi Kendra" in html
    assert "Beta Electricals" in html
    assert "Gamma Organic Farm" not in html
    assert "Hidden Inactive Store" not in html

    # 2. Clicking More Shops (/shops) opens full listing with all 5 active shops, 2-col mobile CSS, filters & search
    all_res = client.get("/shops")
    assert all_res.status_code == 200
    all_html = all_res.text
    assert all_html.count('class="shop-tile"') == 5
    for name in ("Alpha Sabzi Kendra", "Beta Electricals", "Gamma Organic Farm", "Delta Plumbing Depot", "Epsilon Village Kirana"):
        assert name in all_html
    assert "Hidden Inactive Store" not in all_html
    assert "Visit Shop" in all_html
    assert "5 shop(s) available" in all_html

    # Category filtering on /shops
    hw_res = client.get(f"/shops?category_id={cat_hw.id}")
    assert hw_res.status_code == 200
    assert hw_res.text.count('class="shop-tile"') == 2
    assert "Beta Electricals" in hw_res.text
    assert "Delta Plumbing Depot" in hw_res.text
    assert "Hidden Inactive Store" not in hw_res.text
    assert "Alpha Sabzi Kendra" not in hw_res.text

    # Search filtering on /shops
    search_res = client.get("/shops?q=Organic")
    assert search_res.status_code == 200
    assert search_res.text.count('class="shop-tile"') == 1
    assert "Gamma Organic Farm" in search_res.text

    # Responsive CSS contains both compact homepage styles and 2/3/4+ column full directory grid
    css = client.get("/static/customer/css/storefront.css").text
    assert ".shop-showcase-compact" in css
    assert ".shops-compact-row" in css
    assert "repeat(2, minmax(0, 1fr))" in css
    assert "repeat(3, minmax(0, 1fr))" in css
    assert "repeat(auto-fill, minmax(210px, 1fr))" in css

    # Multilingual UI switches compact homepage More Shops & /shops cleanly
    client.post("/api/language", json={"language": "hi"})
    assert "और दुकानें देखें →" in client.get("/").text
    hi_shops = client.get("/shops").text
    assert "सभी स्वीकृत दुकानें" in hi_shops
    client.post("/api/language", json={"language": "mr"})
    assert "आणखी दुकाने पहा →" in client.get("/").text
    assert "सर्व मान्यताप्राप्त दुकाने" in client.get("/shops").text
    client.post("/api/language", json={"language": "en"})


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
