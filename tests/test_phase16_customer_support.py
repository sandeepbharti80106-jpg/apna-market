"""Phase 16 tests for Customer Support profile dropdown menu, support tickets, Admin replies, IDOR & auth security."""

from decimal import Decimal
from pathlib import Path
import re

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.order import Order
from app.models.product import Product
from app.models.user import Address, User
from app.utils.security import CSRF_COOKIE_NAME
from tests.conftest import extract_last_otp


def _register_customer(
    client: TestClient,
    db: Session,
    *,
    name: str,
    email: str,
    mobile: str,
    password: str = "SupportPass1",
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
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": otp}).status_code == 200
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    user = db.query(User).filter(User.email == email).first()
    addr = Address(
        user_id=user.id,
        full_name=name,
        mobile_number=mobile,
        address_line1="Main Bazar 44",
        city="Chitegaon",
        state="Maharashtra",
        pincode="431105",
        is_default=True,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return headers, user, addr


def test_profile_dropdown_order_and_customer_support_end_to_end(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify dropdown menu placement, strict auth/IDOR security, ticket creation, admin replies, and translations."""
    # 1. Guest access strictly blocked
    guest_page = client.get("/support", follow_redirects=False)
    assert guest_page.status_code == 302
    assert guest_page.headers["location"].startswith("/login?next=")
    assert client.get("/api/support/tickets").status_code == 401
    assert (
        client.post(
            "/api/support/tickets",
            json={
                "category": "order_issue",
                "subject": "Guest attempt",
                "description": "Unauthenticated users cannot submit tickets.",
            },
        ).status_code
        == 401
    )

    # Setup product + Customer A order + Customer B
    cat = Category(name="Grocery", slug="grocery-sup", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.flush()
    prod = Product(
        category_id=cat.id,
        name="Premium Atta 5kg",
        slug="premium-atta-5kg",
        sku="SUP-ATTA-5",
        original_price=Decimal("220.00"),
        discounted_price=Decimal("200.00"),
        stock_quantity=15,
        is_active=True,
    )
    db_session.add(prod)
    db_session.commit()

    hdr_b, _, _ = _register_customer(
        client, db_session, name="Vikram Two", email="sup-b@example.com", mobile="9844400002"
    )
    client.cookies.clear()
    hdr_a, user_a, addr_a = _register_customer(
        client, db_session, name="Ananya One", email="sup-a@example.com", mobile="9844400001"
    )

    # Check Profile Dropdown contains items in exact order:
    # 1. My Profile -> 2. My Orders -> 3. Saved Wishlist -> 4. Customer Support -> 5. Logout
    home_html = client.get("/").text
    dd_match = re.search(r'<div class="profile-dropdown">(.*?)</div>', home_html, re.DOTALL)
    assert dd_match is not None
    dd_html = dd_match.group(1)
    idx_profile = dd_html.index('href="/profile"')
    idx_orders = dd_html.index('href="/my-orders"')
    idx_wishlist = dd_html.index('href="/wishlist"')
    idx_support = dd_html.index('href="/support"')
    idx_logout = dd_html.index('id="nav-logout-btn"')
    assert idx_profile < idx_orders < idx_wishlist < idx_support < idx_logout
    assert "Customer Support" in dd_html
    assert "<svg" in dd_html[idx_support:idx_logout]

    # Multilingual dropdown labels (HI & MR)
    client.post("/api/language", json={"language": "hi"})
    assert "ग्राहक सहायता" in client.get("/").text
    client.post("/api/language", json={"language": "mr"})
    assert "ग्राहक सहाय्य" in client.get("/").text
    client.post("/api/language", json={"language": "en"})

    # Place Customer A order
    assert client.post("/api/cart/items", json={"product_id": prod.id, "quantity": 1}, headers=hdr_a).status_code == 201
    order_a = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_a.id, "payment_method": "cod"},
        headers=hdr_a,
    )
    assert order_a.status_code == 201
    order_a_id = order_a.json()["id"]
    order_a_num = order_a.json()["order_number"]

    # Missing CSRF token on cookie-authenticated POST is rejected with 403
    with TestClient(client.app) as cookie_cli:
        assert (
            cookie_cli.post(
                "/api/auth/login",
                json={"email": "sup-a@example.com", "password": "SupportPass1"},
            ).status_code
            == 200
        )
        no_csrf = cookie_cli.post(
            "/api/support/tickets",
            json={
                "category": "order_issue",
                "subject": "No CSRF test",
                "description": "Missing X-CSRF-Token should be blocked.",
            },
        )
        assert no_csrf.status_code == 403

    # Customer A opens /support page and creates ticket linked to Order A
    sup_page = client.get("/support")
    assert sup_page.status_code == 200
    assert "Create Support Ticket" in sup_page.text
    assert order_a_num in sup_page.text

    created = client.post(
        "/api/support/tickets",
        json={
            "category": "delivery_otp",
            "order_id": order_a_id,
            "subject": "Delivery OTP SMS delayed",
            "description": "My order is shipped but I have not received the SMS OTP yet.",
        },
        headers=hdr_a,
    )
    assert created.status_code == 201
    tkt = created.json()
    tkt_id = tkt["id"]
    assert tkt["ticket_number"].startswith("AM-TKT-")
    assert tkt["status"] == "open"
    assert tkt["order_number"] == order_a_num
    assert len(tkt["messages"]) == 1

    # IDOR Protection: Customer B CANNOT link A's order or view/reply to A's ticket
    assert (
        client.post(
            "/api/support/tickets",
            json={
                "category": "order_issue",
                "order_id": order_a_id,
                "subject": "IDOR order link attempt",
                "description": "Trying to link another customer order must fail.",
            },
            headers=hdr_b,
        ).status_code
        == 404
    )
    assert client.get(f"/api/support/tickets/{tkt_id}", headers=hdr_b).status_code == 404
    assert (
        client.post(
            f"/api/support/tickets/{tkt_id}/reply",
            json={"message": "Unauthorized hijack reply"},
            headers=hdr_b,
        ).status_code
        == 404
    )
    assert client.get("/api/support/tickets", headers=hdr_b).json() == []

    # Admin replies & updates status to resolved; customer sees Admin reply & replies back
    admin_tok = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

    # Clear cookies temporarily when checking customer APIs isn't needed with Bearer, check /admin/support UI
    admin_html = client.get("/admin/support", headers=admin_hdr).text
    assert tkt["ticket_number"] in admin_html
    assert "Delivery OTP SMS delayed" in admin_html

    # Customer CANNOT access admin support API
    assert client.get("/api/admin/support/tickets", headers=hdr_a).status_code == 403

    adm_reply = client.patch(
        f"/api/admin/support/tickets/{tkt_id}",
        json={"status": "resolved", "reply_message": "We re-triggered your 6-digit Delivery OTP now."},
        headers=admin_hdr,
    )
    assert adm_reply.status_code == 200
    assert adm_reply.json()["status"] == "resolved"
    assert len(adm_reply.json()["messages"]) == 2
    assert adm_reply.json()["messages"][1]["sender_role"] == "admin"

    # Customer refreshes /support and sees Admin reply and resolved status
    refreshed_sup = client.get("/support", headers=hdr_a).text
    assert "We re-triggered your 6-digit Delivery OTP now." in refreshed_sup
    assert "Resolved" in refreshed_sup

    # Customer sends follow-up reply -> automatically reopens from resolved to open
    cust_reply = client.post(
        f"/api/support/tickets/{tkt_id}/reply",
        json={"message": "Thank you! I got the SMS and verified delivery."},
        headers=hdr_a,
    )
    assert cust_reply.status_code == 200
    assert cust_reply.json()["status"] == "open"
    assert len(cust_reply.json()["messages"]) == 3

    # Admin closes ticket -> customer cannot post further replies to closed ticket
    assert (
        client.patch(
            f"/api/admin/support/tickets/{tkt_id}",
            json={"status": "closed"},
            headers=admin_hdr,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/support/tickets/{tkt_id}/reply",
            json={"message": "Another message on closed ticket"},
            headers=hdr_a,
        ).status_code
        == 400
    )


def test_alembic_support_tickets_migration_preserves_data(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify a4d8e2c7b910 -> c7e3b9a4d210 creates support tables safely with zero data loss."""
    mig_db = tmp_path / "p16_support_mig.db"
    db_url = f"sqlite:///{mig_db}"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "a4d8e2c7b910")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (full_name, email, mobile_number, password_hash, role, is_email_verified, is_active, is_deleted) "
                "VALUES ('Support Keep', 'keep@example.com', '9844400099', '$argon2id$stub', 'customer', 1, 1, 0)"
            )
        )

    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        row = conn.execute(
            text("SELECT email FROM users WHERE email='keep@example.com'")
        ).one()
        assert row[0] == "keep@example.com"
        tbls = {
            r[0]
            for r in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all()
        }
        assert "support_tickets" in tbls
        assert "support_messages" in tbls

    command.downgrade(cfg, "a4d8e2c7b910")
    command.upgrade(cfg, "head")
    eng.dispose()
