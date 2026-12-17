"""Phase 6 tests for shopping cart, wishlist, stock validation, and catalog search."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.product import Product


def _register_and_login_customer(client: TestClient) -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Neha Patel",
            "email": "neha@example.com",
            "mobile_number": "9876540000",
            "password": "NehaPassword1",
            "confirm_password": "NehaPassword1",
        },
    )
    login = client.post(
        "/api/auth/login",
        json={"email": "neha@example.com", "password": "NehaPassword1"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _create_sample_products(db: Session) -> tuple[Product, Product]:
    cat = Category(name="Grocery", slug="grocery", display_order=1, is_active=True)
    db.add(cat)
    db.flush()

    p1 = Product(
        category_id=cat.id,
        name="Cold Pressed Mustard Oil 1L",
        slug="mustard-oil-1l",
        sku="GRC-OIL-1",
        original_price=Decimal("250.00"),
        discounted_price=Decimal("200.00"),
        stock_quantity=3,
        is_active=True,
    )
    p2 = Product(
        category_id=cat.id,
        name="Premium Almonds 500g",
        slug="premium-almonds-500g",
        sku="GRC-ALM-5",
        original_price=Decimal("600.00"),
        discounted_price=Decimal("450.00"),
        stock_quantity=0,
        is_active=True,
    )
    db.add_all([p1, p2])
    db.commit()
    db.refresh(p1)
    db.refresh(p2)
    return p1, p2


def test_cart_calculations_and_stock_limits(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    """Verify cart add/update/remove, shipping skip/threshold toggle, and oversell prevention."""
    p1, p2 = _create_sample_products(db_session)
    headers = _register_and_login_customer(client)

    # Cannot add out-of-stock item
    oos = client.post(
        "/api/cart/items",
        json={"product_id": p2.id, "quantity": 1},
        headers=headers,
    )
    assert oos.status_code == 400

    # Add 2 units of p1 (subtotal = 400.00 > 350 => shipping = 39.00, final = 439.00)
    add1 = client.post(
        "/api/cart/items",
        json={"product_id": p1.id, "quantity": 2},
        headers=headers,
    )
    assert add1.status_code == 201
    summary = add1.json()
    assert summary["total_items"] == 2
    assert Decimal(summary["subtotal_mrp"]) == Decimal("500.00")
    assert Decimal(summary["discount_amount"]) == Decimal("100.00")
    assert Decimal(summary["subtotal"]) == Decimal("400.00")
    assert Decimal(summary["shipping_charge"]) == Decimal("39.00")
    assert Decimal(summary["final_amount"]) == Decimal("439.00")
    assert summary["meets_minimum_order"] is True

    # Exceeding available stock (3) is blocked
    too_many = client.post(
        "/api/cart/items",
        json={"product_id": p1.id, "quantity": 2},
        headers=headers,
    )
    assert too_many.status_code == 400

    # Update quantity to 3 (subtotal = 600.00 > 350 => shipping = 39.00, final = 639.00)
    item_id = summary["items"][0]["id"]
    upd = client.patch(
        f"/api/cart/items/{item_id}",
        json={"quantity": 3},
        headers=headers,
    )
    assert upd.status_code == 200
    assert Decimal(upd.json()["shipping_charge"]) == Decimal("39.00")
    assert Decimal(upd.json()["final_amount"]) == Decimal("639.00")

    # Cart page renders cleanly
    cart_page = client.get("/cart")
    assert cart_page.status_code == 200
    assert "Cold Pressed Mustard Oil 1L" in cart_page.text

    # Delete item removes it
    rem = client.delete(f"/api/cart/items/{item_id}", headers=headers)
    assert rem.status_code == 200
    assert rem.json()["total_items"] == 0


def test_wishlist_add_remove_and_move_to_cart(
    client: TestClient, db_session: Session
) -> None:
    """Verify wishlist CRUD and atomic move-to-cart flow."""
    p1, _ = _create_sample_products(db_session)
    headers = _register_and_login_customer(client)

    add_w = client.post(
        "/api/wishlist/items",
        json={"product_id": p1.id},
        headers=headers,
    )
    assert add_w.status_code == 201
    assert add_w.json()["total_items"] == 1

    wish_page = client.get("/wishlist")
    assert wish_page.status_code == 200
    assert "Cold Pressed Mustard Oil 1L" in wish_page.text

    move = client.post(f"/api/wishlist/items/{p1.id}/move-to-cart", headers=headers)
    assert move.status_code == 200
    assert move.json()["wishlist"]["total_items"] == 0
    assert move.json()["cart"]["total_items"] == 1


def test_tiered_shipping_and_minimum_order_boundaries(
    client: TestClient, db_session: Session
) -> None:
    """Test shipping calculation and order eligibility at all boundaries: 99, 100, 150, 151, 250, 251, 350, 351."""
    from app.services.cart_service import calculate_shipping_charge

    expected_tiers = [
        (Decimal("99.00"), Decimal("0.00"), False),
        (Decimal("100.00"), Decimal("9.00"), True),
        (Decimal("150.00"), Decimal("9.00"), True),
        (Decimal("151.00"), Decimal("19.00"), True),
        (Decimal("250.00"), Decimal("19.00"), True),
        (Decimal("251.00"), Decimal("29.00"), True),
        (Decimal("350.00"), Decimal("29.00"), True),
        (Decimal("351.00"), Decimal("39.00"), True),
    ]
    for amount, expected_ship, _eligible in expected_tiers:
        assert calculate_shipping_charge(amount) == expected_ship

    cat = Category(name="Grocery", slug="grocery-bounds", display_order=2, is_active=True)
    db_session.add(cat)
    db_session.flush()
    re1 = Product(
        category_id=cat.id,
        name="1-Rupee Item",
        slug="one-rupee-item",
        sku="GRC-1RS",
        original_price=Decimal("2.00"),
        discounted_price=Decimal("1.00"),
        stock_quantity=1000,
        is_active=True,
    )
    db_session.add(re1)
    db_session.commit()
    db_session.refresh(re1)

    headers = _register_and_login_customer(client)
    # Build cart using 50-unit increments (schema max=50 per request) and test API + UI at each boundary
    for amount, expected_ship, eligible in expected_tiers:
        client.delete("/api/cart", headers=headers)
        remaining = int(amount)
        while remaining > 0:
            chunk = min(remaining, 50)
            r = client.post(
                "/api/cart/items",
                json={"product_id": re1.id, "quantity": chunk},
                headers=headers,
            )
            assert r.status_code == 201
            remaining -= chunk

        cart = client.get("/api/cart", headers=headers).json()
        assert Decimal(cart["subtotal"]) == amount
        assert Decimal(cart["shipping_charge"]) == expected_ship
        assert Decimal(cart["final_amount"]) == amount + expected_ship
        assert cart["meets_minimum_order"] is eligible

        if not eligible:
            assert cart["minimum_order_message"] == "Minimum order amount is ₹100."
            cart_html = client.get("/cart").text
            assert "Minimum order amount is ₹100." in cart_html
            assert "Not applicable" in cart_html
            chk_html = client.get("/checkout").text
            assert "Minimum order amount is ₹100." in chk_html
        else:
            assert cart["minimum_order_message"] is None
            cart_html = client.get("/cart").text
            assert f"₹{int(expected_ship)}" in cart_html
            assert f"₹{int(amount + expected_ship)}" in cart_html
