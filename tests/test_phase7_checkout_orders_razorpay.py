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
        assert amount_paise == 34900  # 300.00 item + 49.00 shipping = 349.00 -> 34900 paise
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
    assert init_data["amount_paise"] == 34900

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

    # Now place a COD order and have Admin mark it shipped -> delivered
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

    delivered = client.patch(
        f"/api/admin/orders/{cod_order['id']}/status",
        json={"order_status": "delivered"},
        headers=admin_headers,
    )
    assert delivered.status_code == 200
    assert delivered.json()["order_status"] == "delivered"
    assert delivered.json()["payment_status"] == "paid"
