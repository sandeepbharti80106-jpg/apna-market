"""Phase 13 aligned tests verifying single-vendor NEXORA conversion and decommissioned shopkeeper/shop routes."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.product import Product
from tests.conftest import extract_last_otp


def _admin_headers(client: TestClient) -> dict[str, str]:
    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_shopkeeper_registration_otp_approval_rejection_and_rbac_isolation(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify legacy shopkeeper & shop endpoints return 404 while customer & admin auth stay strictly isolated."""
    for legacy_path in (
        "/shopkeeper/login",
        "/shopkeeper/register",
        "/shopkeeper/dashboard",
        "/admin/shops",
        "/admin/shopkeepers",
        "/admin/brands",
        "/shops",
        "/brands",
        "/our-brand",
    ):
        assert client.get(legacy_path).status_code == 404, f"Expected 404 on {legacy_path}"

    for method, api_path in (
        ("POST", "/api/shopkeeper/auth/register"),
        ("POST", "/api/shopkeeper/auth/login"),
        ("GET", "/api/shopkeeper/products"),
        ("GET", "/api/admin/shopkeepers"),
        ("GET", "/api/admin/shops"),
        ("GET", "/api/admin/brands"),
        ("GET", "/api/shops"),
        ("GET", "/api/brands"),
    ):
        resp = client.request(method, api_path, json={})
        assert resp.status_code == 404, f"Expected 404 on {method} {api_path}"

    # Customer login renders single-vendor NEXORA branding without Shopkeeper tab
    login_html = client.get("/login").text
    assert "NEXORA" in login_html
    assert "Shopkeeper" not in login_html


def test_shopkeeper_shop_product_crud_ownership_security_and_storefront_visibility(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify Admin exclusively creates NEXORA single-vendor products and customers see all active catalog items."""
    admin_hdrs = _admin_headers(client)
    cat_res = client.post(
        "/api/admin/categories",
        json={"name": "AI Robotics", "description": "NEXORA Autonomous Hardware"},
        headers=admin_hdrs,
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    # Even if third_party / shop_id fields are submitted in API payload, backend enforces NEXORA single-vendor defaults
    prod_res = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_id,
            "product_origin": "third_party",
            "name": "NEXORA Rover Edge X1",
            "original_price": "4999.00",
            "discounted_price": "3999.00",
            "stock_quantity": 12,
            "is_active": True,
        },
        headers=admin_hdrs,
    )
    assert prod_res.status_code == 201
    prod = prod_res.json()
    assert prod["shop_id"] is None
    assert prod["brand_id"] is None
    assert prod["product_origin"] == "own_brand"
    assert prod["display_brand_name"] == "NEXORA"
    assert prod["is_own_brand"] is True

    # Non-admin customer cannot access /api/admin/products
    assert client.post("/api/admin/products", json={"category_id": cat_id, "name": "Bad", "original_price": "100", "discounted_price": "90", "stock_quantity": 1}).status_code in (401, 403)

    # Product appears on category page and detail page with NEXORA seller badge
    assert "NEXORA Rover Edge X1" in client.get(f"/categories/{cat_id}").text
    detail_html = client.get(f"/products/{prod['id']}").text
    assert "Sold by NEXORA" in detail_html


def test_multivendor_checkout_stock_sync_scoped_orders_cancellation_and_analytics(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify single-vendor NEXORA checkout, stock deduction, order cancellation restoration & admin revenue."""
    admin_hdrs = _admin_headers(client)
    cat_res = client.post(
        "/api/admin/categories",
        json={"name": "Smart Home", "description": "Edge hubs"},
        headers=admin_hdrs,
    )
    cat_id = cat_res.json()["id"]
    p_res = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_id,
            "name": "NEXORA Core Switch",
            "original_price": "500.00",
            "discounted_price": "400.00",
            "stock_quantity": 8,
            "is_active": True,
        },
        headers=admin_hdrs,
    )
    pid = p_res.json()["id"]

    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Neha Buyer",
            "email": "neha-p13@example.com",
            "mobile_number": "9811100099",
            "password": "CustomerPass123",
            "confirm_password": "CustomerPass123",
        },
    )
    assert reg.status_code == 201
    otp = extract_last_otp("neha-p13@example.com")
    assert client.post("/api/auth/verify-email", json={"email": "neha-p13@example.com", "otp": otp}).status_code == 200
    tok = client.post("/api/auth/login", json={"email": "neha-p13@example.com", "password": "CustomerPass123"}).json()["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Neha Buyer",
            "mobile_number": "9811100099",
            "address_line1": "21 Innovation Ave",
            "city": "Pune",
            "state": "MH",
            "pincode": "411001",
            "is_default": True,
        },
        headers=hdrs,
    ).json()

    assert client.post("/api/cart/items", json={"product_id": pid, "quantity": 2}, headers=hdrs).status_code == 201
    order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr["id"], "payment_method": "cod"},
        headers=hdrs,
    ).json()
    assert Decimal(order["subtotal"]) == Decimal("800.00")
    assert Decimal(order["shipping_charge"]) == Decimal("39.00")

    db_session.expire_all()
    assert db_session.get(Product, pid).stock_quantity == 6

    rpt = client.get("/api/admin/reports/summary", headers=admin_hdrs).json()
    assert Decimal(rpt["product_revenue"]) == Decimal("800.00")
    assert Decimal(rpt["total_shipping_charges"]) == Decimal("39.00")

    # Customer cancellation restores stock cleanly
    cancel_res = client.post(f"/api/orders/{order['id']}/cancel", json={"reason": "Changed mind"}, headers=hdrs)
    assert cancel_res.status_code == 200
    db_session.expire_all()
    assert db_session.get(Product, pid).stock_quantity == 8
