"""Phase 14 strict production-readiness audit tests for Apna Market multi-vendor platform."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
from pathlib import Path
import threading

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, settings
from app.database import Base, build_engine
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.models.user import Address, AdminUser, EmailOTP, User
from app.services.auth_service import create_initial_admin
from app.services.order_service import place_cod_order
from app.utils.security import CSRF_COOKIE_NAME, hash_password
from tests.conftest import extract_last_otp


def _register_and_verify_customer(
    client: TestClient,
    db: Session,
    *,
    name: str,
    email: str,
    mobile: str,
    password: str = "BuyerPass123",
) -> tuple[dict, User, Address]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "mobile_number": mobile,
            "password": password,
            "confirm_password": password,
        },
    )
    assert res.status_code == 201
    otp = extract_last_otp(email)
    ver = client.post("/api/auth/verify-email", json={"email": email, "otp": otp})
    assert ver.status_code == 200

    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    user = db.query(User).filter(User.email == email).first()
    addr = Address(
        user_id=user.id,
        full_name=name,
        mobile_number=mobile,
        address_line1="Shop Line 12",
        city="Chitegaon",
        state="Maharashtra",
        pincode="431105",
        is_default=True,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return headers, user, addr


def test_alembic_upgrade_preserves_legacy_data_and_roundtrips_cleanly(
    tmp_path: Path, monkeypatch
) -> None:
    """Upgrade a populated pre-multivendor schema (7b9d4e2a1f30 -> head) with zero data loss."""
    mig_db = tmp_path / "legacy_migration_audit.db"
    db_url = f"sqlite:///{mig_db}"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "7b9d4e2a1f30")

    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO admin_users (full_name, email, password_hash, role, is_active) "
                "VALUES ('Legacy Owner', 'legacy-admin@apna.com', '$argon2id$stub', 'super_admin', 1)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (full_name, email, mobile_number, password_hash, is_email_verified, is_active, is_deleted) "
                "VALUES ('Legacy Buyer', 'legacy-buyer@apna.com', '9800001111', '$argon2id$stub', 1, 1, 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO categories (name, slug, display_order, is_active, is_deleted) "
                "VALUES ('Groceries', 'groceries', 1, 1, 0)"
            )
        )
        cat_id = conn.execute(text("SELECT id FROM categories WHERE slug='groceries'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO shops (name, slug, description, category_id, is_active, is_deleted) "
                "VALUES ('Apna Mart Legacy', 'apna-mart-legacy', 'House store', :cat_id, 1, 0)"
            ),
            {"cat_id": cat_id},
        )
        shop_id = conn.execute(text("SELECT id FROM shops WHERE slug='apna-mart-legacy'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO products (category_id, shop_id, name, slug, sku, original_price, "
                "discounted_price, stock_quantity, low_stock_threshold, is_active, is_featured, is_deleted) "
                "VALUES (:cat_id, :shop_id, 'Basmati Rice', 'basmati-rice', 'LEG-001', 300.00, 250.00, 15, 5, 1, 0, 0)"
            ),
            {"cat_id": cat_id, "shop_id": shop_id},
        )
        user_id = conn.execute(text("SELECT id FROM users WHERE email='legacy-buyer@apna.com'")).scalar_one()
        prod_id = conn.execute(text("SELECT id FROM products WHERE sku='LEG-001'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO orders (order_number, user_id, shipping_full_name, shipping_mobile, "
                "shipping_address_line1, shipping_city, shipping_state, shipping_pincode, "
                "payment_method, order_status, payment_status, subtotal_mrp, discount_amount, "
                "subtotal, shipping_charge, total_amount) "
                "VALUES ('AM-LEG-1001', :uid, 'Legacy Buyer', '9800001111', 'Main Bazar', 'Chitegaon', "
                "'Maharashtra', '431105', 'cod', 'delivered', 'paid', 300.00, 50.00, 250.00, 19.00, 269.00)"
            ),
            {"uid": user_id},
        )
        order_id = conn.execute(text("SELECT id FROM orders WHERE order_number='AM-LEG-1001'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO order_items (order_id, product_id, shop_id, shop_name, product_name, product_sku, "
                "quantity, original_unit_price, unit_price, line_total) "
                "VALUES (:oid, :pid, :sid, 'Apna Mart Legacy', 'Basmati Rice', 'LEG-001', 1, 300.00, 250.00, 250.00)"
            ),
            {"oid": order_id, "pid": prod_id, "sid": shop_id},
        )

    command.upgrade(alembic_cfg, "head")

    with eng.connect() as conn:
        user_row = conn.execute(
            text("SELECT role, full_name FROM users WHERE email='legacy-buyer@apna.com'")
        ).one()
        assert user_row[0] == "customer"
        assert user_row[1] == "Legacy Buyer"

        shop_row = conn.execute(
            text("SELECT shopkeeper_id, approval_status, is_active FROM shops WHERE slug='apna-mart-legacy'")
        ).one()
        assert shop_row[0] is None
        assert shop_row[1] == "approved"
        assert shop_row[2] == 1

        prod_row = conn.execute(
            text("SELECT discounted_price, stock_quantity FROM products WHERE sku='LEG-001'")
        ).one()
        assert Decimal(str(prod_row[0])) == Decimal("250.00")
        assert prod_row[1] == 15

        item_row = conn.execute(
            text("SELECT item_status, shop_id FROM order_items WHERE product_sku='LEG-001'")
        ).one()
        assert item_row[0] == "delivered"
        assert item_row[1] is not None

    # Verify clean downgrade -> re-upgrade roundtrip preserves legacy records
    command.downgrade(alembic_cfg, "7b9d4e2a1f30")
    command.upgrade(alembic_cfg, "head")
    with eng.connect() as conn:
        count_orders = conn.execute(
            text("SELECT COUNT(*) FROM orders WHERE order_number='AM-LEG-1001'")
        ).scalar_one()
        assert count_orders == 1
    eng.dispose()


def test_concurrent_checkout_and_stale_identity_map_prevent_oversell(tmp_path: Path) -> None:
    """Verify concurrent sessions and stale identity-map objects cannot oversell limited stock."""
    db_file = tmp_path / "concurrent_audit.db"
    engine = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    with SessionLocal() as seed_db:
        cat = Category(name="Seeds", slug="seeds", display_order=1, is_active=True)
        seed_db.add(cat)
        seed_db.flush()

        shop = Shop(name="Agro Shop", slug="agro-shop", category_id=cat.id, approval_status="approved", is_active=True)
        seed_db.add(shop)
        seed_db.flush()

        prod = Product(
            category_id=cat.id,
            shop_id=shop.id,
            name="Limited Wheat Bag",
            slug="limited-wheat-bag",
            sku="LWB-1",
            original_price=Decimal("200.00"),
            discounted_price=Decimal("150.00"),
            stock_quantity=3,
            is_active=True,
        )
        u1 = User(
            full_name="Buyer One",
            email="b1@audit.com",
            mobile_number="9800010001",
            password_hash=hash_password("BuyerPass1"),
            is_email_verified=True,
            is_active=True,
        )
        u2 = User(
            full_name="Buyer Two",
            email="b2@audit.com",
            mobile_number="9800010002",
            password_hash=hash_password("BuyerPass1"),
            is_email_verified=True,
            is_active=True,
        )
        seed_db.add_all([prod, u1, u2])
        seed_db.flush()
        a1 = Address(
            user_id=u1.id,
            full_name="Buyer One",
            mobile_number="9800010001",
            address_line1="Street 1",
            city="Chitegaon",
            state="MH",
            pincode="431105",
            is_default=True,
        )
        a2 = Address(
            user_id=u2.id,
            full_name="Buyer Two",
            mobile_number="9800010002",
            address_line1="Street 2",
            city="Chitegaon",
            state="MH",
            pincode="431105",
            is_default=True,
        )
        seed_db.add_all([a1, a2])
        seed_db.commit()
        prod_id, u1_id, a1_id, u2_id, a2_id = prod.id, u1.id, a1.id, u2.id, a2.id

    # Part A: Prove two sessions pre-loading stale stock=3 cannot both deduct qty=2
    s1 = SessionLocal()
    s2 = SessionLocal()
    try:
        p1_stale = s1.query(Product).filter(Product.id == prod_id).first()
        p2_stale = s2.query(Product).filter(Product.id == prod_id).first()
        assert p1_stale.stock_quantity == 3
        assert p2_stale.stock_quantity == 3

        buyer1 = s1.query(User).filter(User.id == u1_id).first()
        buyer2 = s2.query(User).filter(User.id == u2_id).first()

        order1 = place_cod_order(
            s1,
            user=buyer1,
            address_id=a1_id,
            buy_now_product_id=prod_id,
            buy_now_quantity=2,
            idempotency_key="race-1",
        )
        assert order1.order_status == "confirmed"

        with pytest.raises(HTTPException) as exc_info:
            place_cod_order(
                s2,
                user=buyer2,
                address_id=a2_id,
                buy_now_product_id=prod_id,
                buy_now_quantity=2,
                idempotency_key="race-2",
            )
        assert exc_info.value.status_code == 400
        s2.rollback()
    finally:
        s1.close()
        s2.close()

    with SessionLocal() as check_db:
        refreshed = check_db.query(Product).filter(Product.id == prod_id).first()
        assert refreshed.stock_quantity == 1
        # Reset stock to 3 for real two-thread barrier test
        refreshed.stock_quantity = 3
        check_db.query(OrderItem).delete()
        check_db.query(Order).delete()
        check_db.commit()

    # Part B: Real two-thread synchronized concurrent buy-now checkouts for qty=2 against stock=3
    barrier = threading.Barrier(2)

    def _run_concurrent_buy(user_id: int, addr_id: int, key: str) -> str:
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id).first()
            barrier.wait(timeout=5)
            place_cod_order(
                db,
                user=user,
                address_id=addr_id,
                buy_now_product_id=prod_id,
                buy_now_quantity=2,
                idempotency_key=key,
            )
            return "ok"
        except Exception as exc:
            db.rollback()
            return f"rejected:{type(exc).__name__}"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(
            pool.map(
                lambda args: _run_concurrent_buy(*args),
                [(u1_id, a1_id, "thread-a"), (u2_id, a2_id, "thread-b")],
            )
        )

    assert outcomes.count("ok") == 1
    assert sum(1 for r in outcomes if r.startswith("rejected:")) == 1
    with SessionLocal() as verify_db:
        final_prod = verify_db.query(Product).filter(Product.id == prod_id).first()
        assert final_prod.stock_quantity == 1

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_admin_unpaid_razorpay_cancel_partial_vendor_cancel_and_razorpay_race_rollback(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify cancellation inventory invariants across admin, vendor partial cancel, and Razorpay failure rollback."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_audit_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_audit_secret_456")
    rzp_counter = {"n": 0}

    def _fake_gw(**kwargs):
        rzp_counter["n"] += 1
        return {"id": f"order_rzp_audit_{rzp_counter['n']}", "amount": kwargs["amount_paise"], "currency": "INR"}

    monkeypatch.setattr("app.services.order_service.create_razorpay_gateway_order", _fake_gw)

    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    cat = Category(name="Audit Goods", slug="audit-goods", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.commit()
    db_session.refresh(cat)

    # Setup 2 approved shops with 1 shopkeeper for partial cancel testing
    r_sk = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": "Vendor Audit",
            "email": "vaudit@example.com",
            "mobile_number": "9811122233",
            "password": "VendorPass123",
            "confirm_password": "VendorPass123",
            "business_name": "Audit Store A",
            "preferred_category_id": cat.id,
        },
    )
    assert r_sk.status_code == 201
    sk_otp = extract_last_otp("vaudit@example.com")
    assert client.post("/api/shopkeeper/auth/verify-email", json={"email": "vaudit@example.com", "otp": sk_otp}).status_code == 200
    sk_id = r_sk.json()["shopkeeper"]["id"]
    assert client.patch(f"/api/admin/shopkeepers/{sk_id}/approve", headers=admin_headers).status_code == 200
    sk_login = client.post("/api/shopkeeper/auth/login", json={"email": "vaudit@example.com", "password": "VendorPass123"})
    sk_headers = {"Authorization": f"Bearer {sk_login.json()['access_token']}"}

    shop_a = client.post(
        "/api/shopkeeper/shops",
        json={"name": "Audit Shop A", "category_id": cat.id, "is_active": True},
        headers=sk_headers,
    ).json()
    house_shop = Shop(name="House Store", slug="house-store", category_id=cat.id, approval_status="approved", is_active=True)
    db_session.add(house_shop)
    db_session.commit()
    db_session.refresh(house_shop)

    prod_a = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat.id,
            "shop_id": shop_a["id"],
            "name": "Vendor Item A",
            "sku": "VIA-100",
            "original_price": "150.00",
            "discounted_price": "120.00",
            "stock_quantity": 10,
            "is_active": True,
        },
        headers=sk_headers,
    ).json()
    prod_b = Product(
        category_id=cat.id,
        shop_id=house_shop.id,
        name="House Item B",
        slug="house-item-b",
        sku="HIB-200",
        original_price=Decimal("200.00"),
        discounted_price=Decimal("160.00"),
        stock_quantity=10,
        is_active=True,
    )
    db_session.add(prod_b)
    db_session.commit()
    db_session.refresh(prod_b)

    buyer_headers, _, addr = _register_and_verify_customer(
        client, db_session, name="Neha Joshi", email="neha-audit@example.com", mobile="9811133344"
    )

    # 1. Create pending UNPAID Razorpay order -> stock remains 10 -> Admin cancels -> stock MUST stay 10!
    assert client.post("/api/cart/items", json={"product_id": prod_b.id, "quantity": 2}, headers=buyer_headers).status_code == 201
    init_rzp = client.post("/api/payments/razorpay/create-order", json={"address_id": addr.id}, headers=buyer_headers)
    assert init_rzp.status_code == 201
    unpaid_order_id = init_rzp.json()["order_id"]
    db_session.refresh(prod_b)
    assert prod_b.stock_quantity == 10

    admin_cancel_unpaid = client.patch(
        f"/api/admin/orders/{unpaid_order_id}/status",
        json={"order_status": "cancelled", "reason": "Cleanup abandoned payment"},
        headers=admin_headers,
    )
    assert admin_cancel_unpaid.status_code == 200
    assert admin_cancel_unpaid.json()["order_status"] == "cancelled"
    db_session.refresh(prod_b)
    assert prod_b.stock_quantity == 10  # Zero phantom stock inflation!

    # Remove item from cart after unpaid test so Step 2 starts with a clean cart
    cart_now = client.get("/api/cart", headers=buyer_headers).json()
    for c_item in cart_now["items"]:
        client.delete(f"/api/cart/items/{c_item['id']}", headers=buyer_headers)

    # 2. Multi-item COD order (Vendor A qty=2 + House B qty=3):
    # Vendor A cancels A's item (+2 back to 10), then Admin cancels entire order -> A stays 10, B becomes 10!
    assert client.post("/api/cart/items", json={"product_id": prod_a["id"], "quantity": 2}, headers=buyer_headers).status_code == 201
    assert client.post("/api/cart/items", json={"product_id": prod_b.id, "quantity": 3}, headers=buyer_headers).status_code == 201
    cod_order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr.id, "payment_method": "cod"},
        headers=buyer_headers,
    )
    assert cod_order.status_code == 201
    cod_id = cod_order.json()["id"]

    # Vendor A cancels vendor slice
    assert (
        client.patch(
            f"/api/shopkeeper/orders/{cod_id}/status",
            json={"order_status": "cancelled", "reason": "Item A packed damaged"},
            headers=sk_headers,
        ).status_code
        == 200
    )
    pa_row = db_session.query(Product).filter(Product.id == prod_a["id"]).first()
    db_session.refresh(pa_row)
    db_session.refresh(prod_b)
    assert pa_row.stock_quantity == 10
    assert prod_b.stock_quantity == 7

    # Admin now cancels master order -> Item A MUST NOT be restored twice; Item B restored once!
    admin_cancel_rest = client.patch(
        f"/api/admin/orders/{cod_id}/status",
        json={"order_status": "cancelled", "reason": "Customer requested full cancel"},
        headers=admin_headers,
    )
    assert admin_cancel_rest.status_code == 200
    db_session.refresh(pa_row)
    db_session.refresh(prod_b)
    assert pa_row.stock_quantity == 10
    assert prod_b.stock_quantity == 10

    # Re-cancelling as customer returns 400 and never alters stock
    re_cancel = client.post(f"/api/orders/{cod_id}/cancel", json={"reason": "Retry cancel"}, headers=buyer_headers)
    assert re_cancel.status_code == 400
    db_session.refresh(pa_row)
    assert pa_row.stock_quantity == 10

    # 3. Razorpay verify multi-item stock depletion rollback:
    # Cart has A(qty=1, stock=10) + B(qty=2, stock becomes 0 before capture) -> verify fails 409 AND A stays 10!
    assert client.post("/api/cart/items", json={"product_id": prod_a["id"], "quantity": 1}, headers=buyer_headers).status_code == 201
    assert client.post("/api/cart/items", json={"product_id": prod_b.id, "quantity": 2}, headers=buyer_headers).status_code == 201
    rzp2 = client.post("/api/payments/razorpay/create-order", json={"address_id": addr.id}, headers=buyer_headers).json()

    # Simulate concurrent buyer exhausting B's stock to 0 before customer verifies payment
    prod_b.stock_quantity = 0
    db_session.commit()

    sig = hmac.new(
        b"rzp_test_audit_secret_456",
        f"{rzp2['razorpay_order_id']}|pay_rzp_race_001".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    ver2 = client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": rzp2["order_id"],
            "razorpay_order_id": rzp2["razorpay_order_id"],
            "razorpay_payment_id": "pay_rzp_race_001",
            "razorpay_signature": sig,
        },
        headers=buyer_headers,
    )
    assert ver2.status_code == 409
    db_session.refresh(pa_row)
    assert pa_row.stock_quantity == 10  # Rolled back cleanly!


def test_security_csrf_argon2_expired_otp_cross_vendor_and_production_settings(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Audit CSRF cookies, Argon2id hashing, OTP expiry/lockout, cross-vendor IDOR, and prod settings."""
    # 1. Production Settings validation enforces >=32-char SECRET_KEY & CSRF_SECRET_KEY
    with pytest.raises(ValidationError):
        Settings(APP_ENV="production", SECRET_KEY="change-me", CSRF_SECRET_KEY="short")
    prod_cfg = Settings(
        APP_ENV="production",
        SECRET_KEY="S" * 40,
        CSRF_SECRET_KEY="C" * 40,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/apna_market",
    )
    assert prod_cfg.APP_ENV == "production"

    cat = Category(name="Security Cat", slug="security-cat", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.commit()

    # 2. Expired OTP rejection & attempt lockout
    client.post(
        "/api/auth/register",
        json={
            "full_name": "OTP User",
            "email": "otp-audit@example.com",
            "mobile_number": "9822211100",
            "password": "OtpUser123",
            "confirm_password": "OtpUser123",
        },
    )
    valid_otp = extract_last_otp("otp-audit@example.com")
    u_row = db_session.query(User).filter(User.email == "otp-audit@example.com").first()
    assert u_row.password_hash.startswith("$argon2")
    assert admin_account.password_hash.startswith("$argon2")

    otp_rec = (
        db_session.query(EmailOTP)
        .filter(EmailOTP.email == "otp-audit@example.com")
        .order_by(EmailOTP.id.desc())
        .first()
    )
    assert otp_rec is not None
    otp_rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    expired_res = client.post(
        "/api/auth/verify-email",
        json={"email": "otp-audit@example.com", "otp": valid_otp},
    )
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["detail"].lower()

    # Resend fresh OTP, then burn >=5 wrong attempts
    assert client.post("/api/auth/resend-otp", json={"email": "otp-audit@example.com"}).status_code == 200
    fresh_otp = extract_last_otp("otp-audit@example.com")
    wrong_otp = "000000" if fresh_otp != "000000" else "999999"
    for _ in range(5):
        client.post("/api/auth/verify-email", json={"email": "otp-audit@example.com", "otp": wrong_otp})
    locked_res = client.post(
        "/api/auth/verify-email", json={"email": "otp-audit@example.com", "otp": fresh_otp}
    )
    assert locked_res.status_code == 400

    # Verify freshly after one final resend and test cookie-based CSRF enforcement
    assert client.post("/api/auth/resend-otp", json={"email": "otp-audit@example.com"}).status_code == 200
    final_otp = extract_last_otp("otp-audit@example.com")
    assert client.post("/api/auth/verify-email", json={"email": "otp-audit@example.com", "otp": final_otp}).status_code == 200

    with TestClient(client.app) as cookie_client:
        login_res = cookie_client.post(
            "/api/auth/login", json={"email": "otp-audit@example.com", "password": "OtpUser123"}
        )
        assert login_res.status_code == 200
        # Missing X-CSRF-Token on cookie-authenticated POST MUST fail 403
        no_csrf = cookie_client.post(
            "/api/profile/addresses",
            json={
                "full_name": "OTP User",
                "mobile_number": "9822211100",
                "address_line1": "Line 1",
                "city": "Pune",
                "state": "MH",
                "pincode": "411001",
            },
        )
        assert no_csrf.status_code == 403
        # Providing cookie CSRF token header passes
        csrf_val = cookie_client.cookies.get(CSRF_COOKIE_NAME)
        assert csrf_val
        with_csrf = cookie_client.post(
            "/api/profile/addresses",
            json={
                "full_name": "OTP User",
                "mobile_number": "9822211100",
                "address_line1": "Line 1",
                "city": "Pune",
                "state": "MH",
                "pincode": "411001",
            },
            headers={"X-CSRF-Token": csrf_val},
        )
        assert with_csrf.status_code == 201

    # 3. Vendor suspension & reactivation lifecycle + cross-vendor IDOR + requirements check
    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_h = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    r1 = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": "Keeper One",
            "email": "k1-audit@example.com",
            "mobile_number": "9833300001",
            "password": "KeeperPass1",
            "confirm_password": "KeeperPass1",
            "business_name": "K1 Shop",
            "preferred_category_id": cat.id,
        },
    ).json()
    k1_id = r1["shopkeeper"]["id"]
    client.post("/api/shopkeeper/auth/verify-email", json={"email": "k1-audit@example.com", "otp": extract_last_otp("k1-audit@example.com")})
    assert client.patch(f"/api/admin/shopkeepers/{k1_id}/approve", headers=admin_h).status_code == 200
    k1_tok = client.post("/api/shopkeeper/auth/login", json={"email": "k1-audit@example.com", "password": "KeeperPass1"}).json()["access_token"]
    k1_h = {"Authorization": f"Bearer {k1_tok}"}
    shop1 = client.post("/api/shopkeeper/shops", json={"name": "K1 Mart", "category_id": cat.id, "is_active": True}, headers=k1_h).json()
    prod1 = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat.id,
            "shop_id": shop1["id"],
            "name": "K1 Dal",
            "sku": "K1-DAL-01",
            "original_price": "140.00",
            "discounted_price": "120.00",
            "stock_quantity": 10,
            "is_active": True,
        },
        headers=k1_h,
    ).json()

    # Register & approve second shopkeeper and prove total IDOR isolation
    r2 = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": "Keeper Two",
            "email": "k2-audit@example.com",
            "mobile_number": "9833300002",
            "password": "KeeperPass2",
            "confirm_password": "KeeperPass2",
            "business_name": "K2 Shop",
            "preferred_category_id": cat.id,
        },
    ).json()
    k2_id = r2["shopkeeper"]["id"]
    client.post("/api/shopkeeper/auth/verify-email", json={"email": "k2-audit@example.com", "otp": extract_last_otp("k2-audit@example.com")})
    assert client.patch(f"/api/admin/shopkeepers/{k2_id}/approve", headers=admin_h).status_code == 200
    k2_tok = client.post("/api/shopkeeper/auth/login", json={"email": "k2-audit@example.com", "password": "KeeperPass2"}).json()["access_token"]
    k2_h = {"Authorization": f"Bearer {k2_tok}"}

    assert client.get(f"/api/shopkeeper/shops/{shop1['id']}", headers=k2_h).status_code == 403
    assert client.put(f"/api/shopkeeper/shops/{shop1['id']}", json={"name": "Hijacked"}, headers=k2_h).status_code == 403
    assert client.get(f"/api/shopkeeper/products/{prod1['id']}", headers=k2_h).status_code == 403
    assert client.patch(f"/api/shopkeeper/products/{prod1['id']}/quick", json={"discounted_price": "1.00"}, headers=k2_h).status_code == 403
    assert client.post(f"/api/shopkeeper/products/{prod1['id']}/stock", json={"quantity_delta": 50}, headers=k2_h).status_code == 403

    # Suspending K1 blocks & permanently revokes K1's old session token & hides K1's shop; reactivation allows fresh sign-in
    assert client.patch(f"/api/admin/shopkeepers/{k1_id}/suspend", json={"reason": "Policy review"}, headers=admin_h).status_code == 200
    assert client.get("/api/shopkeeper/shops", headers=k1_h).status_code in (401, 403)
    public_shops_while_suspended = client.get("/api/shops").json()["items"]
    assert all(s["id"] != shop1["id"] for s in public_shops_while_suspended)

    assert client.patch(f"/api/admin/shopkeepers/{k1_id}/reactivate", json={"reason": "Cleared"}, headers=admin_h).status_code == 200
    # Old revoked token issued before suspension remains revoked even after reactivation
    assert client.get("/api/shopkeeper/shops", headers=k1_h).status_code in (401, 403)
    # Re-authenticating creates a fresh active session
    k1_fresh = client.post("/api/shopkeeper/auth/login", json={"email": "k1-audit@example.com", "password": "KeeperPass1"}).json()["access_token"]
    assert client.get("/api/shopkeeper/shops", headers={"Authorization": f"Bearer {k1_fresh}"}).status_code == 200
    public_shops_after = client.get("/api/shops").json()["items"]
    assert any(s["id"] == shop1["id"] for s in public_shops_after)

    # Confirm gunicorn & core dependencies are declared for Render deployment
    reqs_text = Path("requirements.txt").read_text(encoding="utf-8").lower()
    for dep in ("fastapi", "uvicorn", "gunicorn", "sqlalchemy", "alembic", "psycopg", "cloudinary", "razorpay", "argon2-cffi"):
        assert dep in reqs_text
