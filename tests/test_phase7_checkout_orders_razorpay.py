"""Phase 7 tests for checkout, COD orders, stock updates, cancellation, and Razorpay verification."""

from decimal import Decimal
import hashlib
import hmac

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.product import Product
from app.models.user import Address, User
from app.utils.email import email_outbox
from app.utils.sms import sms_outbox


def _setup_buyer_and_product(client: TestClient, db: Session) -> tuple[dict, int, int]:
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Vikram Rao",
            "email": "vikram@example.com",
            "mobile_number": "9888877777",
            "password": "VikramPassword1",
            "confirm_password": "VikramPassword1",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "vikram@example.com", "password": "VikramPassword1"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    user = db.query(User).filter(User.email == "vikram@example.com").first()

    addr = Address(
        user_id=user.id,
        full_name="Vikram Rao",
        mobile_number="9888877777",
        address_line1="18 Residency Road",
        city="Bengaluru",
        state="Karnataka",
        pincode="560025",
        is_default=True,
    )
    cat = Category(name="Hardware", slug="hardware", display_order=2, is_active=True)
    db.add_all([addr, cat])
    db.flush()

    prod = Product(
        category_id=cat.id,
        name="Steel Claw Hammer",
        slug="steel-claw-hammer",
        sku="HDW-HAM-01",
        original_price=Decimal("400.00"),
        discounted_price=Decimal("300.00"),
        stock_quantity=10,
        is_active=True,
    )
    db.add(prod)
    db.commit()
    db.refresh(addr)
    db.refresh(prod)
    return headers, addr.id, prod.id


def test_cod_checkout_idempotency_and_cancellation_stock_restore(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify COD checkout deducts stock, prevents duplicate submission, and cancellation restores stock."""
    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)

    client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 2}, headers=headers)

    # 2 * 300 = 600 >= 499 => free shipping => total 600.00
    order1 = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr_id,
            "payment_method": "cod",
            "idempotency_key": "idem-cod-123",
        },
        headers=headers,
    )
    assert order1.status_code == 201
    o_data = order1.json()
    assert Decimal(o_data["total_amount"]) == Decimal("600.00")
    assert o_data["order_status"] == "confirmed"
    assert o_data["payment_status"] == "cod_pending"

    # Reusing the same idempotency_key returns existing order without duplicating stock deduction
    order_dup = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr_id,
            "payment_method": "cod",
            "idempotency_key": "idem-cod-123",
        },
        headers=headers,
    )
    assert order_dup.status_code == 201
    assert order_dup.json()["id"] == o_data["id"]

    prod = db_session.query(Product).filter(Product.id == prod_id).first()
    db_session.refresh(prod)
    assert prod.stock_quantity == 8

    # Cart is now empty
    assert client.get("/api/cart", headers=headers).json()["total_items"] == 0

    # Cancel order restores stock back to 10
    cancel_res = client.post(
        f"/api/orders/{o_data['id']}/cancel",
        json={"reason": "Ordered wrong item"},
        headers=headers,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["order_status"] == "cancelled"
    db_session.refresh(prod)
    assert prod.stock_quantity == 10


def test_razorpay_signature_verification_and_failure_handling(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    """Verify backend Razorpay order creation, HMAC signature verification, and tampering rejection."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_unit_key_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_unit_secret_456")

    def fake_rzp_create(*, amount_paise: int, receipt: str, notes=None):
        assert amount_paise == 30000  # 300.00 item + 0.00 shipping = 300.00 -> 30000 paise
        return {
            "id": "order_rzp_test_999",
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt,
        }

    monkeypatch.setattr(
        "app.services.order_service.create_razorpay_gateway_order", fake_rzp_create
    )

    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)
    client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1}, headers=headers)

    init_res = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": addr_id, "idempotency_key": "idem-rzp-001"},
        headers=headers,
    )
    assert init_res.status_code == 201
    init_data = init_res.json()
    assert init_data["razorpay_order_id"] == "order_rzp_test_999"
    assert init_data["amount_paise"] == 30000

    # Forged signature MUST fail and NOT deduct stock
    forged = client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": init_data["order_id"],
            "razorpay_order_id": "order_rzp_test_999",
            "razorpay_payment_id": "pay_rzp_test_111",
            "razorpay_signature": "forged_invalid_signature_value",
        },
        headers=headers,
    )
    assert forged.status_code == 400
    prod = db_session.query(Product).filter(Product.id == prod_id).first()
    db_session.refresh(prod)
    assert prod.stock_quantity == 10

    # Valid backend HMAC-SHA256 signature succeeds
    valid_sig = hmac.new(
        b"rzp_test_unit_secret_456",
        b"order_rzp_test_999|pay_rzp_test_111",
        hashlib.sha256,
    ).hexdigest()

    verified = client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": init_data["order_id"],
            "razorpay_order_id": "order_rzp_test_999",
            "razorpay_payment_id": "pay_rzp_test_111",
            "razorpay_signature": valid_sig,
        },
        headers=headers,
    )
    assert verified.status_code == 200
    assert verified.json()["order_status"] == "confirmed"
    assert verified.json()["payment_status"] == "paid"

    db_session.refresh(prod)
    assert prod.stock_quantity == 9

    # Replaying verification does NOT double-deduct stock
    replay = client.post(
        "/api/payments/razorpay/verify",
        json={
            "order_id": init_data["order_id"],
            "razorpay_order_id": "order_rzp_test_999",
            "razorpay_payment_id": "pay_rzp_test_111",
            "razorpay_signature": valid_sig,
        },
        headers=headers,
    )
    assert replay.status_code == 200
    db_session.refresh(prod)
    assert prod.stock_quantity == 9
    assert any("Order Confirmed" in m.subject for m in email_outbox.messages)


def test_razorpay_failed_payment_and_admin_order_status(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify failed payment cancellation and admin order delivery status updates."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_unit_key_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_unit_secret_456")
    monkeypatch.setattr(
        "app.services.order_service.create_razorpay_gateway_order",
        lambda **kwargs: {"id": "order_rzp_fail_222", "amount": kwargs["amount_paise"], "currency": "INR"},
    )

    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)
    client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1}, headers=headers)

    init_res = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": addr_id},
        headers=headers,
    ).json()

    fail_res = client.post(
        "/api/payments/razorpay/fail",
        json={
            "order_id": init_res["order_id"],
            "razorpay_order_id": "order_rzp_fail_222",
            "reason": "User cancelled UPI prompt",
        },
        headers=headers,
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["order_status"] == "cancelled"
    assert fail_res.json()["payment_status"] == "failed"

    # Now place a COD order and have Admin mark it shipped -> verify mobile Delivery OTP -> delivered
    cod_order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_id, "payment_method": "cod"},
        headers=headers,
    ).json()

    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Cannot mark delivered without OTP
    no_otp = client.patch(
        f"/api/admin/orders/{cod_order['id']}/status",
        json={"order_status": "delivered"},
        headers=admin_headers,
    )
    assert no_otp.status_code == 400

    # Marking shipped generates and dispatches 6-digit Delivery OTP to mobile SMS + customer view
    shipped = client.patch(
        f"/api/admin/orders/{cod_order['id']}/status",
        json={"order_status": "shipped"},
        headers=admin_headers,
    )
    assert shipped.status_code == 200
    assert shipped.json()["order_status"] == "shipped"
    assert shipped.json()["delivery_otp_sent"] is True
    # Admin payload NEVER leaks plaintext delivery_otp
    assert "delivery_otp" not in shipped.json()
    assert len(sms_outbox.messages) == 1
    assert cod_order["order_number"] in sms_outbox.messages[0].message

    # Owning customer sees the active OTP in API & /my-orders page
    cust_order = client.get(f"/api/orders/{cod_order['id']}", headers=headers).json()
    otp = cust_order["delivery_otp"]
    assert otp is not None and len(otp) == 6 and otp.isdigit()
    assert otp in sms_outbox.messages[0].message

    # Wrong OTP is rejected
    wrong_otp = "000000" if otp != "000000" else "999999"
    bad_deliv = client.patch(
        f"/api/admin/orders/{cod_order['id']}/status",
        json={"order_status": "delivered", "delivery_otp": wrong_otp},
        headers=admin_headers,
    )
    assert bad_deliv.status_code == 400

    # Valid OTP confirms delivery and marks COD paid
    delivered = client.patch(
        f"/api/admin/orders/{cod_order['id']}/status",
        json={"order_status": "delivered", "delivery_otp": otp},
        headers=admin_headers,
    )
    assert delivered.status_code == 200
    assert delivered.json()["order_status"] == "delivered"
    assert delivered.json()["payment_status"] == "paid"
    assert delivered.json()["delivery_otp_verified_at"] is not None

    # Customer no longer sees active OTP once delivered
    after_cust = client.get(f"/api/orders/{cod_order['id']}", headers=headers).json()
    assert after_cust["delivery_otp"] is None


def test_delivery_otp_resend_and_attempt_lockout(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify admin resend delivery OTP endpoint and 5-attempt lockout protection."""
    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)
    client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1}, headers=headers)
    order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_id, "payment_method": "cod"},
        headers=headers,
    ).json()

    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    client.patch(
        f"/api/admin/orders/{order['id']}/status",
        json={"order_status": "shipped"},
        headers=admin_headers,
    )
    first_otp = client.get(f"/api/orders/{order['id']}", headers=headers).json()["delivery_otp"]
    wrong = "111111" if first_otp != "111111" else "222222"

    for _ in range(5):
        r = client.patch(
            f"/api/admin/orders/{order['id']}/status",
            json={"order_status": "delivered", "delivery_otp": wrong},
            headers=admin_headers,
        )
        assert r.status_code == 400

    # Even correct old OTP is blocked after 5 failed attempts until admin resends
    locked = client.patch(
        f"/api/admin/orders/{order['id']}/status",
        json={"order_status": "delivered", "delivery_otp": first_otp},
        headers=admin_headers,
    )
    assert locked.status_code == 400
    assert "Maximum delivery OTP attempts" in locked.json()["detail"]

    resend = client.post(
        f"/api/admin/orders/{order['id']}/send-delivery-otp",
        headers=admin_headers,
    )
    assert resend.status_code == 200
    assert "masked_mobile" in resend.json()
    new_otp = client.get(f"/api/orders/{order['id']}", headers=headers).json()["delivery_otp"]

    # Also verify customer /my-orders page renders the OTP and even pre-shipped Send OTP shows it
    my_orders_html = client.get("/my-orders").text
    assert new_otp in my_orders_html

    ok = client.patch(
        f"/api/admin/orders/{order['id']}/status",
        json={"order_status": "delivered", "delivery_otp": new_otp},
        headers=admin_headers,
    )
    assert ok.status_code == 200
    assert ok.json()["order_status"] == "delivered"


def test_send_delivery_otp_while_confirmed_is_visible_to_customer(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify Send OTP on confirmed/processing order displays OTP in customer /my-orders immediately."""
    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)
    client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1}, headers=headers)
    order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_id, "payment_method": "cod"},
        headers=headers,
    ).json()
    assert order["order_status"] == "confirmed"

    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    sent = client.post(f"/api/admin/orders/{order['id']}/send-delivery-otp", headers=admin_headers)
    assert sent.status_code == 200

    cust_order = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    otp = cust_order["delivery_otp"]
    assert otp is not None and len(otp) == 6
    assert otp in client.get("/my-orders").text


def test_direct_place_order_buy_now_preserves_cart_and_validates_stock(
    client: TestClient, db_session: Session
) -> None:
    """Verify Place Order direct checkout buys single product without wiping unrelated cart items."""
    headers, addr_id, prod_id = _setup_buyer_and_product(client, db_session)
    cat_id = db_session.query(Product).filter(Product.id == prod_id).first().category_id
    other_prod = Product(
        category_id=cat_id,
        name="Cordless Drill",
        slug="cordless-drill",
        sku="HDW-DRL-02",
        original_price=Decimal("2000.00"),
        discounted_price=Decimal("1500.00"),
        stock_quantity=5,
        is_active=True,
    )
    db_session.add(other_prod)
    db_session.commit()
    db_session.refresh(other_prod)

    # Put other_prod in the customer's cart
    client.post("/api/cart/items", json={"product_id": other_prod.id, "quantity": 1}, headers=headers)

    # Direct checkout HTML page renders buy_now item cleanly
    buy_now_page = client.get(f"/checkout?buy_now={prod_id}&qty=2")
    assert buy_now_page.status_code == 200
    assert "Steel Claw Hammer" in buy_now_page.text
    assert "BUY_NOW_PRODUCT_ID" in buy_now_page.text

    # Direct COD checkout for 2 units of prod_id (600.00)
    buy_res = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr_id,
            "payment_method": "cod",
            "buy_now_product_id": prod_id,
            "buy_now_quantity": 2,
        },
        headers=headers,
    )
    assert buy_res.status_code == 201
    order_data = buy_res.json()
    assert len(order_data["items"]) == 1
    assert order_data["items"][0]["product_id"] == prod_id
    assert order_data["items"][0]["quantity"] == 2
    assert Decimal(order_data["total_amount"]) == Decimal("600.00")

    # Stock deducted for prod_id, while unrelated cart item remains intact
    prod = db_session.query(Product).filter(Product.id == prod_id).first()
    db_session.refresh(prod)
    assert prod.stock_quantity == 8

    cart_after = client.get("/api/cart", headers=headers).json()
    assert cart_after["total_items"] == 1
    assert cart_after["items"][0]["product_id"] == other_prod.id

    # Overselling via buy_now is blocked
    oversell = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr_id,
            "payment_method": "cod",
            "buy_now_product_id": prod_id,
            "buy_now_quantity": 50,
        },
        headers=headers,
    )
    assert oversell.status_code == 400
