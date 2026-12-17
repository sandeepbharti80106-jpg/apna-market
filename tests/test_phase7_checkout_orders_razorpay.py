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

    # 2 * 300 = 600 > 350 => ₹39 shipping => total 639.00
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
    assert Decimal(o_data["shipping_charge"]) == Decimal("39.00")
    assert Decimal(o_data["total_amount"]) == Decimal("639.00")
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
        assert amount_paise == 32900  # 300.00 item + 29.00 shipping = 329.00 -> 32900 paise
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
    assert init_data["amount_paise"] == 32900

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

    # Direct COD checkout for 2 units of prod_id (600.00 + 39.00 shipping = 639.00)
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
    assert Decimal(order_data["shipping_charge"]) == Decimal("39.00")
    assert Decimal(order_data["total_amount"]) == Decimal("639.00")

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


def test_my_orders_displays_products_ordered_details_and_order_sections(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify /my-orders shows Products Ordered (thumbnail, name, qty, unit price, subtotal) before timeline and OTP."""
    from app.models.product import ProductImage

    headers, addr_id, hammer_id = _setup_buyer_and_product(client, db_session)
    cat_id = db_session.query(Product).filter(Product.id == hammer_id).first().category_id

    gajar = Product(
        category_id=cat_id,
        name="Gajar",
        slug="gajar",
        sku="GRC-GAJ-01",
        original_price=Decimal("60.00"),
        discounted_price=Decimal("50.00"),
        stock_quantity=20,
        is_active=True,
    )
    tomato = Product(
        category_id=cat_id,
        name="Tomato",
        slug="tomato",
        sku="GRC-TOM-01",
        original_price=Decimal("40.00"),
        discounted_price=Decimal("30.00"),
        stock_quantity=20,
        is_active=True,
    )
    db_session.add_all([gajar, tomato])
    db_session.flush()
    db_session.add(
        ProductImage(
            product_id=gajar.id,
            image_url="/uploads/products/gajar-thumb.jpg",
            alt_text="Fresh Gajar",
            is_primary=True,
            display_order=0,
        )
    )
    db_session.commit()

    client.post("/api/cart/items", json={"product_id": gajar.id, "quantity": 1}, headers=headers)
    client.post("/api/cart/items", json={"product_id": tomato.id, "quantity": 2}, headers=headers)

    order_res = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_id, "payment_method": "cod"},
        headers=headers,
    )
    assert order_res.status_code == 201
    order_data = order_res.json()
    assert Decimal(order_data["subtotal"]) == Decimal("110.00")
    assert Decimal(order_data["shipping_charge"]) == Decimal("9.00")
    assert Decimal(order_data["total_amount"]) == Decimal("119.00")

    # Send Delivery OTP so OTP card is also rendered below products & timeline
    admin_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    client.post(f"/api/admin/orders/{order_data['id']}/send-delivery-otp", headers=admin_headers)
    otp = client.get(f"/api/orders/{order_data['id']}", headers=headers).json()["delivery_otp"]

    html = client.get("/my-orders").text
    assert f"Order #{order_data['order_number']}" in html
    assert "Products Ordered" in html
    assert "2 items" in html
    assert "/uploads/products/gajar-thumb.jpg" in html
    assert "/static/customer/images/product-placeholder.svg" in html
    assert "Gajar" in html
    assert "₹50 &times; 1" in html
    assert "Item Total" in html
    assert "Tomato" in html
    assert "₹30 &times; 2" in html
    assert "₹60" in html
    assert "Subtotal: <strong>₹110</strong>" in html
    assert "Shipping Charge: <strong>₹9</strong>" in html
    assert "Total: <strong>₹119</strong>" in html
    assert otp in html

    # Verify ordering inside card: Order Header -> Products Ordered -> Timeline -> Delivery OTP
    pos_order = html.index(f"Order #{order_data['order_number']}")
    pos_products = html.index("Products Ordered")
    pos_timeline = html.index('class="order-timeline"')
    pos_otp = html.index("Delivery Confirmation OTP")
    assert pos_order < pos_products < pos_timeline < pos_otp


def test_shipping_and_minimum_order_enforced_for_cod_and_razorpay(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    """Verify minimum ₹100 rule and tiered shipping apply identically to COD and Razorpay."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_unit_key_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_unit_secret_456")

    created_amounts: list[int] = []

    def fake_rzp_create(*, amount_paise: int, receipt: str, notes=None):
        created_amounts.append(amount_paise)
        return {
            "id": f"order_rzp_{len(created_amounts)}",
            "amount": amount_paise,
            "currency": "INR",
            "receipt": receipt,
        }

    monkeypatch.setattr(
        "app.services.order_service.create_razorpay_gateway_order", fake_rzp_create
    )

    headers, addr_id, hammer_id = _setup_buyer_and_product(client, db_session)
    cat_id = db_session.query(Product).filter(Product.id == hammer_id).first().category_id

    # Create exact-price items to test all boundaries at checkout
    items_by_price = {}
    for price in (99, 100, 150, 151, 250, 251, 350, 351):
        p = Product(
            category_id=cat_id,
            name=f"Item {price}",
            slug=f"item-{price}",
            sku=f"TST-{price}",
            original_price=Decimal(f"{price}.00"),
            discounted_price=Decimal(f"{price}.00"),
            stock_quantity=20,
            is_active=True,
        )
        db_session.add(p)
        db_session.flush()
        items_by_price[price] = p.id
    db_session.commit()

    # ₹99 is blocked for both COD and Razorpay (cart + buy_now)
    client.post("/api/cart/items", json={"product_id": items_by_price[99], "quantity": 1}, headers=headers)
    cod_99 = client.post(
        "/api/orders/checkout",
        json={"address_id": addr_id, "payment_method": "cod"},
        headers=headers,
    )
    assert cod_99.status_code == 400
    assert cod_99.json()["detail"] == "Minimum order amount is ₹100."

    rzp_99 = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": addr_id},
        headers=headers,
    )
    assert rzp_99.status_code == 400
    assert rzp_99.json()["detail"] == "Minimum order amount is ₹100."

    buy_now_99 = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr_id,
            "payment_method": "cod",
            "buy_now_product_id": items_by_price[99],
            "buy_now_quantity": 1,
        },
        headers=headers,
    )
    assert buy_now_99.status_code == 400
    assert buy_now_99.json()["detail"] == "Minimum order amount is ₹100."
    client.delete("/api/cart", headers=headers)

    # All eligible boundaries via COD and Razorpay match exact backend shipping tiers
    tiers = [
        (100, Decimal("9.00")),
        (150, Decimal("9.00")),
        (151, Decimal("19.00")),
        (250, Decimal("19.00")),
        (251, Decimal("29.00")),
        (350, Decimal("29.00")),
        (351, Decimal("39.00")),
    ]
    for price, expected_ship in tiers:
        expected_total = Decimal(f"{price}.00") + expected_ship
        cod_res = client.post(
            "/api/orders/checkout",
            json={
                "address_id": addr_id,
                "payment_method": "cod",
                "buy_now_product_id": items_by_price[price],
                "buy_now_quantity": 1,
            },
            headers=headers,
        )
        assert cod_res.status_code == 201
        cod_json = cod_res.json()
        assert Decimal(cod_json["subtotal"]) == Decimal(f"{price}.00")
        assert Decimal(cod_json["shipping_charge"]) == expected_ship
        assert Decimal(cod_json["total_amount"]) == expected_total

        rzp_res = client.post(
            "/api/payments/razorpay/create-order",
            json={
                "address_id": addr_id,
                "buy_now_product_id": items_by_price[price],
                "buy_now_quantity": 1,
            },
            headers=headers,
        )
        assert rzp_res.status_code == 201
        assert rzp_res.json()["amount_paise"] == int(expected_total * 100)

