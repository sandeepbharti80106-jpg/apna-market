"""Phase 13 comprehensive tests for Multi-Vendor Marketplace (Shopkeepers, RBAC, Storefront, Orders & Analytics)."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.config import settings
from app.models.product import Product
from app.models.shop import Shop
from app.models.shopkeeper import Shopkeeper
from app.services.shopkeeper_service import calculate_vendor_commission_preview, parse_bulk_product_csv
from tests.conftest import extract_last_otp


def _png_bytes(color=(16, 120, 90)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (100, 100), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _admin_headers(client: TestClient) -> dict[str, str]:
    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _register_verify_approve_shopkeeper(
    client: TestClient,
    admin_hdrs: dict[str, str],
    *,
    full_name: str,
    email: str,
    mobile: str,
    password: str,
    shop_name: str,
    category_id: int | None,
) -> dict:
    reg = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "mobile_number": mobile,
            "password": password,
            "confirm_password": password,
            "business_name": shop_name,
            "preferred_category_id": category_id,
            "business_address": "Station Road, Chitegaon",
            "business_description": f"{shop_name} quality local products.",
        },
    )
    assert reg.status_code == 201, reg.text
    sk_id = reg.json()["shopkeeper"]["id"]
    assert reg.json()["shopkeeper"]["approval_status"] == "pending"

    # Cannot log in before OTP verification
    pre_otp_login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": email, "password": password},
    )
    assert pre_otp_login.status_code == 403

    otp = extract_last_otp(email)
    verify = client.post(
        "/api/shopkeeper/auth/verify-email",
        json={"email": email, "otp": otp},
    )
    assert verify.status_code == 200
    assert verify.json()["is_email_verified"] is True

    # Still cannot log in while application status is pending admin approval
    pending_login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": email, "password": password},
    )
    assert pending_login.status_code == 403
    assert "pending" in pending_login.json()["detail"].lower()

    # Admin approves application
    approve = client.patch(
        f"/api/admin/shopkeepers/{sk_id}/approve",
        json={"reason": "KYC verified"},
        headers=admin_hdrs,
    )
    assert approve.status_code == 200, approve.text
    assert approve.json()["approval_status"] == "approved"

    login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {
        "shopkeeper_id": sk_id,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
        "csrf": login.json()["csrf_token"],
    }


def test_shopkeeper_registration_otp_approval_rejection_and_rbac_isolation(
    client: TestClient, admin_account
) -> None:
    """Verify Customer vs Shopkeeper account options, OTP gate, Admin approve/reject/suspend, and 3-way RBAC."""
    admin_hdrs = _admin_headers(client)
    cat = client.post(
        "/api/admin/categories",
        json={"name": "Vegetables", "display_order": 1},
        headers=admin_hdrs,
    ).json()

    # Auth pages offer both Customer and Shopkeeper account options + i18n
    assert "Shopkeeper" in client.get("/login").text
    assert "Shopkeeper" in client.get("/register").text
    assert "Customer" in client.get("/shopkeeper/login").text
    assert "Customer" in client.get("/shopkeeper/register").text
    client.post("/api/language", json={"language": "hi"})
    assert "दुकानदार" in client.get("/login").text
    client.post("/api/language", json={"language": "en"})

    # Public admin registration remains unavailable
    assert client.post("/api/admin/auth/register", json={"email": "x@y.com", "password": "Password123"}).status_code in (404, 405)

    # Rejection workflow
    rej_reg = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": "Rejected Vendor",
            "email": "rejectsk@example.com",
            "mobile_number": "9000011223",
            "password": "VendorPass123",
            "confirm_password": "VendorPass123",
            "business_name": "Unverified Stall",
            "preferred_category_id": cat["id"],
        },
    )
    assert rej_reg.status_code == 201
    rej_id = rej_reg.json()["shopkeeper"]["id"]
    otp_rej = extract_last_otp("rejectsk@example.com")
    client.post("/api/shopkeeper/auth/verify-email", json={"email": "rejectsk@example.com", "otp": otp_rej})
    rej_res = client.patch(
        f"/api/admin/shopkeepers/{rej_id}/reject",
        json={"reason": "Missing GST/shop docs"},
        headers=admin_hdrs,
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["approval_status"] == "rejected"

    rej_login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": "rejectsk@example.com", "password": "VendorPass123"},
    )
    assert rej_login.status_code == 403
    assert "rejected" in rej_login.json()["detail"].lower()

    # Approved shopkeeper login & cross-role isolation
    sk = _register_verify_approve_shopkeeper(
        client,
        admin_hdrs,
        full_name="Patil Vendor",
        email="patil@example.com",
        mobile="9888811111",
        password="VendorPassword1",
        shop_name="Patil Agro Store",
        category_id=cat["id"],
    )

    # Shopkeeper cannot access customer API or login as customer or access admin API/pages
    assert client.get("/api/auth/me", headers=sk["headers"]).status_code == 403
    assert client.get("/api/admin/dashboard", headers=sk["headers"]).status_code == 403
    assert client.post(
        "/api/auth/login",
        json={"email": "patil@example.com", "password": "VendorPassword1"},
    ).status_code == 403

    # Registered customer cannot access shopkeeper APIs or pages
    client.cookies.clear()
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Regular Buyer",
            "email": "regbuyer@example.com",
            "mobile_number": "9777711111",
            "password": "BuyerPassword1",
            "confirm_password": "BuyerPassword1",
        },
    )
    cust_login = client.post(
        "/api/auth/login",
        json={"email": "regbuyer@example.com", "password": "BuyerPassword1"},
    )
    assert cust_login.status_code == 200
    cust_hdrs = {"Authorization": f"Bearer {cust_login.json()['access_token']}"}
    assert client.get("/api/shopkeeper/dashboard", headers=cust_hdrs).status_code == 403
    assert client.get("/shopkeeper/dashboard", follow_redirects=False).status_code == 403

    # Guest cannot access shopkeeper portal
    client.cookies.clear()
    assert client.get("/api/shopkeeper/dashboard").status_code == 401
    assert client.get("/shopkeeper/dashboard", follow_redirects=False).headers["location"] == "/shopkeeper/login"

    # Admin suspending shopkeeper immediately revokes active shopkeeper bearer token too
    susp = client.patch(
        f"/api/admin/shopkeepers/{sk['shopkeeper_id']}/suspend",
        json={"reason": "Policy check"},
        headers=admin_hdrs,
    )
    assert susp.status_code == 200
    assert susp.json()["approval_status"] == "suspended"
    assert client.get("/api/shopkeeper/dashboard", headers=sk["headers"]).status_code == 403


def test_shopkeeper_shop_product_crud_ownership_security_and_storefront_visibility(
    client: TestClient, admin_account, db_session: Session, tmp_path: Path, monkeypatch
) -> None:
    """Verify Shopkeeper CRUD, image uploads, cross-vendor IDOR protection, storefront visibility & stock checks."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    admin_hdrs = _admin_headers(client)

    cat_veg = client.post("/api/admin/categories", json={"name": "Vegetables", "display_order": 1}, headers=admin_hdrs).json()
    cat_groc = client.post("/api/admin/categories", json={"name": "Grocery", "display_order": 2}, headers=admin_hdrs).json()

    sk_a = _register_verify_approve_shopkeeper(
        client,
        admin_hdrs,
        full_name="Vendor A",
        email="vendora@example.com",
        mobile="9111100001",
        password="VendorAPass1",
        shop_name="A-One Sabzi Mandi",
        category_id=cat_veg["id"],
    )
    sk_b = _register_verify_approve_shopkeeper(
        client,
        admin_hdrs,
        full_name="Vendor B",
        email="vendorb@example.com",
        mobile="9111100002",
        password="VendorBPass1",
        shop_name="Bharat Kirana Store",
        category_id=cat_groc["id"],
    )

    # Vendor A lists auto-provisioned shop, uploads logo, edits details, and creates a second shop
    shops_a = client.get("/api/shopkeeper/shops", headers=sk_a["headers"]).json()
    assert len(shops_a) == 1
    shop_a_id = shops_a[0]["id"]

    logo_res = client.post(
        f"/api/shopkeeper/shops/{shop_a_id}/logo",
        files={"file": ("logo.png", _png_bytes(), "image/png")},
        headers=sk_a["headers"],
    )
    assert logo_res.status_code == 200
    assert logo_res.json()["logo_url"] is not None

    upd_shop = client.put(
        f"/api/shopkeeper/shops/{shop_a_id}",
        json={"description": "Direct farm fresh vegetables", "address": "Market Yard"},
        headers=sk_a["headers"],
    )
    assert upd_shop.status_code == 200
    assert upd_shop.json()["address"] == "Market Yard"

    # Vendor A adds products + multiple images
    prod_a1 = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat_veg["id"],
            "shop_id": shop_a_id,
            "name": "Fresh Spinach",
            "original_price": "60.00",
            "discounted_price": "50.00",
            "stock_quantity": 10,
        },
        headers=sk_a["headers"],
    )
    assert prod_a1.status_code == 201, prod_a1.text
    p_a1_id = prod_a1.json()["id"]

    img1 = client.post(
        f"/api/shopkeeper/products/{p_a1_id}/images",
        files={"file": ("sp1.png", _png_bytes((20, 150, 40)), "image/png")},
        headers=sk_a["headers"],
    )
    assert img1.status_code == 201
    img2 = client.post(
        f"/api/shopkeeper/products/{p_a1_id}/images?is_primary=true",
        files={"file": ("sp2.png", _png_bytes((40, 180, 60)), "image/png")},
        headers=sk_a["headers"],
    )
    assert img2.status_code == 201

    # Quick price/stock update + atomic stock adjust
    quick = client.patch(
        f"/api/shopkeeper/products/{p_a1_id}/quick",
        json={"discounted_price": "45.00", "stock_quantity": 8},
        headers=sk_a["headers"],
    )
    assert quick.status_code == 200
    assert Decimal(quick.json()["discounted_price"]) == Decimal("45.00")
    assert quick.json()["stock_quantity"] == 8

    # Vendor B creates own product in Vendor B shop
    shops_b = client.get("/api/shopkeeper/shops", headers=sk_b["headers"]).json()
    shop_b_id = shops_b[0]["id"]
    prod_b1 = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat_groc["id"],
            "shop_id": shop_b_id,
            "name": "Organic Jaggery 1kg",
            "original_price": "120.00",
            "discounted_price": "110.00",
            "stock_quantity": 0,  # out of stock!
        },
        headers=sk_b["headers"],
    )
    assert prod_b1.status_code == 201
    p_b1_id = prod_b1.json()["id"]

    # Cross-vendor ownership security (Vendor B cannot access/edit/delete Vendor A's shop or product)
    assert client.get(f"/api/shopkeeper/shops/{shop_a_id}", headers=sk_b["headers"]).status_code == 403
    assert client.put(f"/api/shopkeeper/shops/{shop_a_id}", json={"name": "Hijacked"}, headers=sk_b["headers"]).status_code == 403
    assert client.get(f"/api/shopkeeper/products/{p_a1_id}", headers=sk_b["headers"]).status_code == 403
    assert client.put(f"/api/shopkeeper/products/{p_a1_id}", json={"discounted_price": "1.00"}, headers=sk_b["headers"]).status_code == 403
    assert client.patch(f"/api/shopkeeper/products/{p_a1_id}/toggle", headers=sk_b["headers"]).status_code == 403
    assert client.post(f"/api/shopkeeper/products/{p_a1_id}/stock", json={"quantity_delta": 50}, headers=sk_b["headers"]).status_code == 403
    assert client.delete(f"/api/shopkeeper/products/{p_a1_id}", headers=sk_b["headers"]).status_code == 403

    # Storefront visibility & shop-wise filtering (logged-in customer sees homepage & /shops)
    client.cookies.clear()
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Cart Tester",
            "email": "cartt@example.com",
            "mobile_number": "9666611111",
            "password": "CartPassword1",
            "confirm_password": "CartPassword1",
        },
    )
    client.post("/api/auth/login", json={"email": "cartt@example.com", "password": "CartPassword1"})
    home_html = client.get("/").text
    assert "A-One Sabzi Mandi" in home_html
    assert "Bharat Kirana Store" in home_html
    shops_dir_html = client.get("/shops").text
    assert "A-One Sabzi Mandi" in shops_dir_html
    assert "Bharat Kirana Store" in shops_dir_html

    shop_page_html = client.get(f"/shops/{shop_a_id}/products").text
    assert "Fresh Spinach" in shop_page_html
    assert "Organic Jaggery" not in shop_page_html

    # Shop filter API & category page shop filter work properly
    api_filtered = client.get(f"/api/products?shop_id={shop_a_id}").json()
    assert api_filtered["total"] == 1
    assert api_filtered["items"][0]["shop_name"] == "A-One Sabzi Mandi"

    cat_filtered = client.get(f"/categories/{cat_veg['id']}?shop_id={shop_a_id}").text
    assert "Fresh Spinach" in cat_filtered
    assert "A-One Sabzi Mandi" in cat_filtered

    # Out-of-stock product cannot be added to customer cart
    csrf = client.cookies.get("am_csrf_token")
    oos_cart = client.post(
        "/api/cart/items",
        json={"product_id": p_b1_id, "quantity": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert oos_cart.status_code == 400
    assert "out of stock" in oos_cart.json()["detail"].lower()

    # Over-stock request blocked
    over_stock = client.post(
        "/api/cart/items",
        json={"product_id": p_a1_id, "quantity": 15},
        headers={"X-CSRF-Token": csrf},
    )
    assert over_stock.status_code == 400

    # Admin suspends Shop B -> immediately hidden from storefront & APIs!
    client.patch(f"/api/admin/shops/{shop_b_id}/suspend", headers=admin_hdrs)
    assert "Bharat Kirana Store" not in client.get("/").text
    assert "Bharat Kirana Store" not in client.get("/shops").text
    assert client.get(f"/shops/{shop_b_id}").status_code == 404
    assert client.get(f"/products/{p_b1_id}").status_code == 404


def test_multivendor_checkout_stock_sync_scoped_orders_cancellation_and_analytics(
    client: TestClient, admin_account, db_session: Session
) -> None:
    """Verify multi-vendor checkout, stock deduction/restore, vendor order isolation, and admin/vendor reports."""
    admin_hdrs = _admin_headers(client)
    cat = client.post("/api/admin/categories", json={"name": "Grocery", "display_order": 1}, headers=admin_hdrs).json()

    sk1 = _register_verify_approve_shopkeeper(
        client,
        admin_hdrs,
        full_name="Vendor One",
        email="v1@example.com",
        mobile="9222200001",
        password="VendorOnePass1",
        shop_name="Kisan Grains",
        category_id=cat["id"],
    )
    sk2 = _register_verify_approve_shopkeeper(
        client,
        admin_hdrs,
        full_name="Vendor Two",
        email="v2@example.com",
        mobile="9222200002",
        password="VendorTwoPass1",
        shop_name="Desi Spices",
        category_id=cat["id"],
    )

    s1_id = client.get("/api/shopkeeper/shops", headers=sk1["headers"]).json()[0]["id"]
    s2_id = client.get("/api/shopkeeper/shops", headers=sk2["headers"]).json()[0]["id"]

    p1 = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat["id"],
            "shop_id": s1_id,
            "name": "Kolam Rice 2kg",
            "original_price": "160.00",
            "discounted_price": "120.00",
            "stock_quantity": 12,
        },
        headers=sk1["headers"],
    ).json()
    p2 = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat["id"],
            "shop_id": s2_id,
            "name": "Goda Masala 500g",
            "original_price": "110.00",
            "discounted_price": "90.00",
            "stock_quantity": 10,
        },
        headers=sk2["headers"],
    ).json()

    # Customer registers, adds address, puts both vendor items in cart, places COD order
    client.cookies.clear()
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Multi Buyer",
            "email": "mbuyer@example.com",
            "mobile_number": "9555512345",
            "password": "MultiPassword1",
            "confirm_password": "MultiPassword1",
        },
    )
    c_login = client.post("/api/auth/login", json={"email": "mbuyer@example.com", "password": "MultiPassword1"})
    c_token = c_login.json()["access_token"]
    c_hdrs = {"Authorization": f"Bearer {c_token}"}

    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Multi Buyer",
            "mobile_number": "9555512345",
            "address_line1": "Plot 12, MIDC",
            "city": "Chitegaon",
            "state": "Maharashtra",
            "pincode": "431105",
            "is_default": True,
        },
        headers=c_hdrs,
    ).json()

    client.post("/api/cart/items", json={"product_id": p1["id"], "quantity": 2}, headers=c_hdrs)
    client.post("/api/cart/items", json={"product_id": p2["id"], "quantity": 1}, headers=c_hdrs)

    order_res = client.post(
        "/api/orders/checkout",
        json={"address_id": addr["id"], "payment_method": "cod", "idempotency_key": "mv-ord-001"},
        headers=c_hdrs,
    )
    assert order_res.status_code == 201, order_res.text
    order_id = order_res.json()["id"]

    # Stock decreased atomically for both vendors
    assert client.get(f"/api/shopkeeper/products/{p1['id']}", headers=sk1["headers"]).json()["stock_quantity"] == 10
    assert client.get(f"/api/shopkeeper/products/{p2['id']}", headers=sk2["headers"]).json()["stock_quantity"] == 9

    # Vendor 1 sees ONLY Vendor 1 items (₹240.00); Vendor 2 sees ONLY Vendor 2 items (₹90.00)
    v1_orders = client.get("/api/shopkeeper/orders", headers=sk1["headers"]).json()
    assert len(v1_orders) == 1
    assert len(v1_orders[0]["items"]) == 1
    assert v1_orders[0]["items"][0]["product_name"] == "Kolam Rice 2kg"
    assert Decimal(v1_orders[0]["vendor_subtotal"]) == Decimal("240.00")

    v2_orders = client.get("/api/shopkeeper/orders", headers=sk2["headers"]).json()
    assert len(v2_orders) == 1
    assert len(v2_orders[0]["items"]) == 1
    assert v2_orders[0]["items"][0]["product_name"] == "Goda Masala 500g"
    assert Decimal(v2_orders[0]["vendor_subtotal"]) == Decimal("90.00")

    # Vendor 1 advances fulfillment status through allowed workflow: confirmed -> processing -> shipped
    assert client.patch(
        f"/api/shopkeeper/orders/{order_id}/status",
        json={"order_status": "delivered"},
        headers=sk1["headers"],
    ).status_code == 400  # Cannot skip processing/shipped straight to delivered

    proc = client.patch(
        f"/api/shopkeeper/orders/{order_id}/status",
        json={"order_status": "processing"},
        headers=sk1["headers"],
    )
    assert proc.status_code == 200
    assert proc.json()["vendor_status"] == "processing"

    ship = client.patch(
        f"/api/shopkeeper/orders/{order_id}/status",
        json={"order_status": "shipped"},
        headers=sk1["headers"],
    )
    assert ship.status_code == 200
    assert ship.json()["vendor_status"] == "shipped"
    assert ship.json()["delivery_otp_sent"] is True

    # Vendor 1 dashboard & reports reflect scoped revenue ₹240.00 and 2 units
    v1_rep = client.get("/api/shopkeeper/reports/summary", headers=sk1["headers"]).json()
    assert v1_rep["total_orders"] == 1
    assert v1_rep["total_product_sales"] == 2
    assert Decimal(v1_rep["total_revenue"]) == Decimal("240.00")

    # Admin reports aggregate both shops properly
    admin_rep = client.get("/api/admin/reports/summary", headers=admin_hdrs).json()
    shop_rev_map = {s["shop_name"]: Decimal(s["revenue"]) for s in admin_rep["shop_sales"]}
    assert shop_rev_map["Kisan Grains"] == Decimal("240.00")
    assert shop_rev_map["Desi Spices"] == Decimal("90.00")

    # Customer cancels a separate Buy Now order -> stock restored atomically & excluded from reports!
    buy_now_ord = client.post(
        "/api/orders/checkout",
        json={
            "address_id": addr["id"],
            "payment_method": "cod",
            "idempotency_key": "mv-ord-002",
            "buy_now_product_id": p1["id"],
            "buy_now_quantity": 2,
        },
        headers=c_hdrs,
    )
    assert buy_now_ord.status_code == 201
    bn_id = buy_now_ord.json()["id"]
    assert client.get(f"/api/shopkeeper/products/{p1['id']}", headers=sk1["headers"]).json()["stock_quantity"] == 8

    cancel_res = client.post(
        f"/api/orders/{bn_id}/cancel",
        json={"reason": "Ordered by mistake"},
        headers=c_hdrs,
    )
    assert cancel_res.status_code == 200
    assert client.get(f"/api/shopkeeper/products/{p1['id']}", headers=sk1["headers"]).json()["stock_quantity"] == 10

    v1_rep_after = client.get("/api/shopkeeper/reports/summary", headers=sk1["headers"]).json()
    assert Decimal(v1_rep_after["total_revenue"]) == Decimal("240.00")

    # Future-ready hooks sanity check
    comm_preview = calculate_vendor_commission_preview(Decimal("240.00"), Decimal("5.00"))
    assert comm_preview["commission_amount"] == Decimal("12.00")
    assert comm_preview["net_payout"] == Decimal("228.00")
    csv_rows = parse_bulk_product_csv("name,sku,original_price,discounted_price,stock_quantity\nSalt 1kg,SLT-1,25,20,40")
    assert len(csv_rows) == 1 and csv_rows[0]["stock_quantity"] == 40
