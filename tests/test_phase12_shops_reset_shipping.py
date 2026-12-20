"""Phase 12 comprehensive tests for Dynamic Shops, Secure Sales Reset, and Editable Shipping Conditions."""

from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.config import settings
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import Product
from app.models.shop import Shop
from app.models.store_setting import StoreSetting
from app.models.user import Address, User
from app.models.wishlist import Wishlist, WishlistItem
from app.services.report_service import get_dashboard_metrics, get_sales_reports


def _make_png_bytes(color: tuple[int, int, int] = (30, 58, 138)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _login_admin(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _register_customer(
    client: TestClient,
    *,
    name: str = "Ananya Verma",
    email: str = "ananya@example.com",
    mobile: str = "9876543211",
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "mobile_number": mobile,
            "password": "StrongPassword1",
            "confirm_password": "StrongPassword1",
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword1"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": name,
            "mobile_number": mobile,
            "address_line1": "24 Market Yard Road",
            "city": "Chitegaon",
            "state": "Maharashtra",
            "pincode": "431105",
            "is_default": True,
        },
        headers=headers,
    )
    assert addr.status_code == 201
    return {"headers": headers, "address_id": addr.json()["id"], "user_email": email}


def _add_to_cart_exact(
    client: TestClient, headers: dict[str, str], product_id: int, total_qty: int
) -> None:
    client.delete("/api/cart", headers=headers)
    rem = total_qty
    while rem > 0:
        chunk = min(rem, 50)
        res = client.post(
            "/api/cart/items",
            json={"product_id": product_id, "quantity": chunk},
            headers=headers,
        )
        assert res.status_code == 201
        rem -= chunk


def test_dynamic_shops_crud_storefront_isolation_safe_delete_and_i18n(
    client: TestClient, db_session: Session, admin_account, tmp_path: Path, monkeypatch
) -> None:
    """Verify full Admin Shop CRUD, Category/Shop pages, isolation, safe delete preserving orders, and EN/HI/MR i18n."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    # Create two categories
    cat_veg = Category(name="Vegetables", slug="vegetables", display_order=1, is_active=True)
    cat_hw = Category(name="Hardware", slug="hardware", display_order=2, is_active=True)
    db_session.add_all([cat_veg, cat_hw])
    db_session.commit()

    # Customer cannot create/edit/delete admin shops
    cust = _register_customer(client)

    # Authenticated customer sees compact Shop by Store empty state + More Shops link above Shop by Category
    home_empty = client.get("/")
    assert home_empty.status_code == 200
    assert "Shop by Store" in home_empty.text
    assert "More Shops" in home_empty.text
    assert "No Shops Available" in home_empty.text
    assert home_empty.text.index('id="shop-by-store"') < home_empty.text.index('id="shop-by-category"')
    assert (
        client.post(
            "/api/admin/shops",
            json={"name": "Unauthorized Shop", "category_id": cat_veg.id},
            headers=cust["headers"],
        ).status_code
        == 403
    )
    assert client.get("/admin/shops").status_code == 403

    # Admin logs in and creates shops across categories
    admin_headers = _login_admin(client)
    s1_res = client.post(
        "/api/admin/shops",
        json={
            "name": "Fresh Vegetable Shop",
            "slug": "fresh-vegetable-shop",
            "description": "Farm fresh greens harvested every morning.",
            "category_id": cat_veg.id,
            "is_active": True,
        },
        headers=admin_headers,
    )
    assert s1_res.status_code == 201
    s1_id = s1_res.json()["id"]

    # Upload shop logo
    logo_res = client.post(
        f"/api/admin/shops/{s1_id}/logo",
        files={"file": ("logo.png", _make_png_bytes((22, 163, 74)), "image/png")},
        headers=admin_headers,
    )
    assert logo_res.status_code == 200
    assert logo_res.json()["logo_url"].startswith("/uploads/shops/")

    s2_res = client.post(
        "/api/admin/shops",
        json={
            "name": "Electrical Hardware Shop",
            "description": "Switches, wires & power tools.",
            "category_id": cat_hw.id,
            "is_active": True,
        },
        headers=admin_headers,
    )
    assert s2_res.status_code == 201
    s2_id = s2_res.json()["id"]

    s3_res = client.post(
        "/api/admin/shops",
        json={
            "name": "Hidden Draft Store",
            "description": "Not live yet.",
            "category_id": cat_veg.id,
            "is_active": False,
        },
        headers=admin_headers,
    )
    assert s3_res.status_code == 201
    s3_id = s3_res.json()["id"]

    # Create products assigned strictly to respective shops via Admin API
    p_veg = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_veg.id,
            "shop_id": s1_id,
            "name": "Organic Spinach Bunch",
            "original_price": "150.00",
            "discounted_price": "120.00",
            "stock_quantity": 20,
            "is_active": True,
        },
        headers=admin_headers,
    )
    assert p_veg.status_code == 201
    p_veg_id = p_veg.json()["id"]
    assert p_veg.json()["shop_id"] == s1_id
    assert p_veg.json()["shop_name"] == "Fresh Vegetable Shop"

    p_hw = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_hw.id,
            "shop_id": s2_id,
            "name": "LED Tester Screwdriver",
            "original_price": "200.00",
            "discounted_price": "160.00",
            "stock_quantity": 10,
            "is_active": True,
        },
        headers=admin_headers,
    )
    assert p_hw.status_code == 201

    p_hidden_shop = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_veg.id,
            "shop_id": s3_id,
            "name": "Secret Farm Onion",
            "original_price": "100.00",
            "discounted_price": "80.00",
            "stock_quantity": 15,
            "is_active": True,
        },
        headers=admin_headers,
    )
    assert p_hidden_shop.status_code == 201

    # Homepage displays compact Shop by Store (max 2 cards + More Shops) above Shop by Category
    home_html = client.get("/").text
    assert "Fresh Vegetable Shop" in home_html
    assert "Electrical Hardware Shop" in home_html
    assert "Hidden Draft Store" not in home_html
    assert "Visit Shop" in home_html
    assert 'class="shop-compact-card"' in home_html
    assert 'id="more-shops-link"' in home_html
    assert 'href="/shops"' in home_html
    assert 'class="category-tile"' in home_html
    assert home_html.index('id="shop-by-store"') < home_html.index('id="shop-by-category"')

    # Full /shops ("More Shops") page renders the full Shop by Store grid and cards
    all_shops_html = client.get("/shops").text
    assert "Fresh Vegetable Shop" in all_shops_html
    assert "Electrical Hardware Shop" in all_shops_html
    assert "Hidden Draft Store" not in all_shops_html
    assert 'class="shop-tile"' in all_shops_html
    assert 'class="category-tile-icon shop-tile-icon"' in all_shops_html
    assert "shop-visit-btn" in all_shops_html

    css_text = client.get("/static/customer/css/storefront.css").text
    assert "repeat(auto-fill, minmax(210px, 1fr))" in css_text
    assert "repeat(3, minmax(0, 1fr))" in css_text
    assert "repeat(2, minmax(0, 1fr))" in css_text

    # Category page shows only its associated active shops in compact layout (supports search)
    veg_cat_html = client.get(f"/categories/{cat_veg.id}").text
    assert "Shops in this Category" in veg_cat_html
    assert "Fresh Vegetable Shop" in veg_cat_html
    assert 'class="shop-compact-card"' in veg_cat_html
    assert "Electrical Hardware Shop" not in veg_cat_html
    assert "Hidden Draft Store" not in veg_cat_html
    assert "Secret Farm Onion" not in veg_cat_html

    # Shop detail page isolates products strictly to that shop (accessible by id or slug)
    shop1_html = client.get(f"/shops/{s1_id}").text
    assert "Fresh Vegetable Shop" in shop1_html
    assert "Organic Spinach Bunch" in shop1_html
    assert "LED Tester Screwdriver" not in shop1_html
    assert client.get("/shops/fresh-vegetable-shop").status_code == 200
    assert client.get(f"/shops/{s3_id}").status_code == 404  # inactive shop blocked

    # Toggle active shop off and verify it disappears; toggle back on
    toggled = client.patch(f"/api/admin/shops/{s2_id}/toggle", headers=admin_headers)
    assert toggled.status_code == 200 and toggled.json()["is_active"] is False
    assert "Electrical Hardware Shop" not in client.get("/").text
    client.patch(f"/api/admin/shops/{s2_id}/toggle", headers=admin_headers)
    assert "Electrical Hardware Shop" in client.get("/").text

    # Edit shop details
    upd = client.put(
        f"/api/admin/shops/{s1_id}",
        json={"name": "Fresh Greens Mart", "description": "Updated morning harvest daily."},
        headers=admin_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Fresh Greens Mart"

    # Admin Manage Shops page filtering works
    admin_shops_html = client.get("/admin/shops?q=Greens&status=active").text
    assert "Fresh Greens Mart" in admin_shops_html
    assert "Electrical Hardware Shop" not in admin_shops_html

    # Place an order containing product from Shop 1
    _add_to_cart_exact(client, cust["headers"], p_veg_id, 1)
    ord_res = client.post(
        "/api/orders/checkout",
        json={"address_id": cust["address_id"], "payment_method": "cod"},
        headers=cust["headers"],
    )
    assert ord_res.status_code == 201
    order_id = ord_res.json()["id"]
    assert ord_res.json()["items"][0]["shop_name"] == "Fresh Greens Mart"

    # Multilingual UI check (EN / HI / MR) across Shop sections
    client.post("/api/language", json={"language": "hi"})
    hi_home = client.get("/").text
    assert "स्टोर के अनुसार खरीदें" in hi_home
    assert "और दुकानें देखें →" in hi_home
    assert "दुकान देखें" in hi_home
    assert "Fresh Greens Mart" in hi_home  # Shop name stays intact
    hi_shop = client.get(f"/shops/{s1_id}").text
    assert "दुकान के उत्पाद" in hi_shop

    client.post("/api/language", json={"language": "mr"})
    mr_home = client.get("/").text
    assert "दुकानानुसार खरेदी करा" in mr_home
    assert "आणखी दुकाने पहा →" in mr_home
    assert "दुकान पहा" in mr_home
    mr_cat = client.get(f"/categories/{cat_veg.id}").text
    assert "या श्रेणीतील दुकाने" in mr_cat
    client.post("/api/language", json={"language": "en"})

    # Safe deletion: deleting Fresh Greens Mart detaches product & preserves order + item snapshot
    del_res = client.delete(f"/api/admin/shops/{s1_id}", headers=admin_headers)
    assert del_res.status_code == 200
    assert client.get(f"/shops/{s1_id}").status_code == 404

    db_session.expire_all()
    prod_after = db_session.query(Product).filter(Product.id == p_veg_id).first()
    assert prod_after is not None and prod_after.shop_id is None
    assert prod_after.stock_quantity == 19

    ord_after = db_session.query(Order).filter(Order.id == order_id).first()
    assert ord_after is not None
    assert ord_after.items[0].product_name == "Organic Spinach Bunch"
    assert ord_after.items[0].shop_name == "Fresh Greens Mart"
    assert "Fresh Greens Mart" in client.get("/my-orders").text


def test_secure_sales_data_reset_preserves_non_sales_and_requires_verified_backup(
    client: TestClient, db_session: Session, admin_account, tmp_path: Path, monkeypatch
) -> None:
    """Verify verified backup creation, exact RESET SALES gate, rollback on failure, zero KPIs, and data preservation."""
    monkeypatch.setattr(settings, "BACKUP_DIR", str(tmp_path / "backups"))

    # Setup category, shop, products, customer, wishlist, custom store settings, and orders
    cat = Category(name="Grocery", slug="grocery-reset", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.flush()
    shop = Shop(name="Chitegaon Kirana", slug="chitegaon-kirana", category_id=cat.id, is_active=True)
    db_session.add(shop)
    db_session.flush()

    prod = Product(
        category_id=cat.id,
        shop_id=shop.id,
        name="Toor Dal 1kg",
        slug="toor-dal-reset-test",
        sku="GRC-RESET-1",
        original_price=Decimal("160.00"),
        discounted_price=Decimal("140.00"),
        stock_quantity=42,
        is_active=True,
    )
    db_session.add(prod)
    db_session.commit()

    cust = _register_customer(client, email="ravi@example.com", mobile="9998887776", name="Ravi Deshpande")
    # Save item in wishlist (must survive sales reset)
    w_res = client.post("/api/wishlist/items", json={"product_id": prod.id}, headers=cust["headers"])
    assert w_res.status_code == 201

    # Admin configures custom settings (online payment disabled, custom shipping) - must survive reset
    admin_headers = _login_admin(client)
    client.put(
        "/api/admin/settings",
        json={"online_payment_enabled": False},
        headers=admin_headers,
    )
    client.put(
        "/api/admin/settings/shipping",
        json={
            "minimum_order_amount": "140.00",
            "shipping_tier1_min": "140.00",
            "shipping_tier1_max": "200.00",
            "shipping_tier1_charge": "12.00",
            "shipping_tier2_min": "200.00",
            "shipping_tier2_max": "400.00",
            "shipping_tier2_charge": "22.00",
            "shipping_tier3_min": "400.00",
            "shipping_tier3_max": "600.00",
            "shipping_tier3_charge": "32.00",
            "shipping_tier4_min": "600.00",
            "shipping_tier4_charge": "42.00",
        },
        headers=admin_headers,
    )

    # Customer places two orders (COD confirmed + later cancelled)
    _add_to_cart_exact(client, cust["headers"], prod.id, 1)  # ₹140 -> shipping ₹12 -> total ₹152
    o1 = client.post(
        "/api/orders/checkout",
        json={"address_id": cust["address_id"], "payment_method": "cod"},
        headers=cust["headers"],
    )
    assert o1.status_code == 201
    _add_to_cart_exact(client, cust["headers"], prod.id, 2)  # ₹280 -> shipping ₹22 -> total ₹302
    o2 = client.post(
        "/api/orders/checkout",
        json={"address_id": cust["address_id"], "payment_method": "cod"},
        headers=cust["headers"],
    )
    assert o2.status_code == 201

    db_session.expire_all()
    prod_stock_before_reset = db_session.query(Product).filter(Product.id == prod.id).one().stock_quantity
    assert prod_stock_before_reset == 39

    metrics_before = get_dashboard_metrics(db_session)
    assert metrics_before["total_orders"] == 2
    assert metrics_before["product_revenue"] == Decimal("420.00")
    assert metrics_before["total_shipping_charges"] == Decimal("34.00")
    assert metrics_before["total_revenue"] == Decimal("454.00")
    assert len(metrics_before["best_sellers"]) == 1

    # 1. Unauthorized user cannot call reset endpoint
    assert (
        client.post(
            "/api/admin/settings/reset-sales",
            json={"confirmation_phrase": "RESET SALES"},
            headers=cust["headers"],
        ).status_code
        == 403
    )

    # 2. Wrong phrase rejected with 400; orders untouched
    bad_phrase = client.post(
        "/api/admin/settings/reset-sales",
        json={"confirmation_phrase": "reset sales"},
        headers=admin_headers,
    )
    assert bad_phrase.status_code == 400
    assert db_session.query(Order).count() == 2

    # 3. Backup failure aborts reset without deleting anything
    monkeypatch.setattr(
        "app.services.sales_reset_service.create_verified_sales_backup",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("Disk full simulated")),
    )
    failed_backup = client.post(
        "/api/admin/settings/reset-sales",
        json={"confirmation_phrase": "RESET SALES"},
        headers=admin_headers,
    )
    assert failed_backup.status_code == 500
    assert db_session.query(Order).count() == 2
    monkeypatch.undo()
    monkeypatch.setattr(settings, "BACKUP_DIR", str(tmp_path / "backups"))

    # 4. Transaction rollback works on mid-delete DB exception (real backup runs, DB fails on Order delete)
    orig_query = db_session.query

    class _FailingQueryWrapper:
        def __init__(self, real_q):
            self._q = real_q

        def __getattr__(self, name):
            return getattr(self._q, name)

        def delete(self, *args, **kwargs):
            raise RuntimeError("Simulated DB failure on delete")

    def _fail_on_order_delete(entity, *args, **kwargs):
        q = orig_query(entity, *args, **kwargs)
        if entity is Order:
            return _FailingQueryWrapper(q)
        return q

    monkeypatch.setattr(db_session, "query", _fail_on_order_delete)
    from app.services.sales_reset_service import reset_sales_data as _direct_reset

    try:
        _direct_reset(db_session, admin_email="admin@apnamarket.com", confirmation_phrase="RESET SALES")
        raise AssertionError("Expected HTTPException on simulated DB failure")
    except Exception as exc:
        assert "rolled back" in str(getattr(exc, "detail", exc)).lower()
    monkeypatch.undo()
    monkeypatch.setattr(settings, "BACKUP_DIR", str(tmp_path / "backups"))

    db_session.expire_all()
    assert db_session.query(Order).count() == 2
    assert db_session.query(Payment).count() == 2

    # 5. Execute real Sales Data Reset via API
    reset_res = client.post(
        "/api/admin/settings/reset-sales",
        json={"confirmation_phrase": "RESET SALES"},
        headers=admin_headers,
    )
    assert reset_res.status_code == 200
    reset_body = reset_res.json()
    assert reset_body["orders_cleared"] == 2
    assert reset_body["order_items_cleared"] == 2
    assert reset_body["payments_cleared"] == 2
    assert "/admin/dashboard" in reset_body["redirect_url"]

    # Verify real backup file exists on disk and SHA-256 passes
    backup_path = Path(reset_body["backup_file"])
    assert backup_path.is_file()
    backup_json = json.loads(backup_path.read_text(encoding="utf-8"))
    recomputed = hashlib.sha256(
        json.dumps(backup_json["data"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert recomputed == reset_body["backup_sha256"]
    assert len(backup_json["data"]["orders"]) == 2

    # Assert dashboard KPIs & reports are now zero while Customers, Products, Stock, Shops, Categories, Wishlists & Settings survive!
    db_session.expire_all()
    metrics_after = get_dashboard_metrics(db_session)
    assert metrics_after["total_revenue"] == Decimal("0.00")
    assert metrics_after["product_revenue"] == Decimal("0.00")
    assert metrics_after["total_shipping_charges"] == Decimal("0.00")
    assert metrics_after["total_orders"] == 0
    assert metrics_after["pending_orders"] == 0
    assert metrics_after["best_sellers"] == []
    assert metrics_after["total_customers"] == 1
    assert metrics_after["total_products"] == 1

    reports_after = get_sales_reports(db_session, days=30)
    assert reports_after["total_revenue"] == Decimal("0.00")
    assert reports_after["total_shipping_charges"] == Decimal("0.00")
    assert reports_after["total_orders"] == 0
    assert reports_after["cancelled_orders"] == 0
    assert reports_after["daily_sales"] == []
    assert reports_after["monthly_sales"] == []
    assert reports_after["best_sellers"] == []

    # Preserved records verification
    assert db_session.query(Product).filter(Product.id == prod.id).one().stock_quantity == prod_stock_before_reset
    assert db_session.query(Shop).filter(Shop.id == shop.id, Shop.is_deleted.is_(False)).count() == 1
    assert db_session.query(Category).filter(Category.id == cat.id, Category.is_deleted.is_(False)).count() == 1
    assert db_session.query(WishlistItem).count() == 1
    setting = db_session.query(StoreSetting).filter(StoreSetting.id == 1).one()
    assert setting.online_payment_enabled is False
    assert Decimal(setting.minimum_order_amount) == Decimal("140.00")

    dash_html = client.get(reset_body["redirect_url"]).text
    assert "Sales Data Reset Successfully" in dash_html
    assert "₹0" in dash_html


def test_dynamic_editable_shipping_conditions_validation_checkout_and_historical_preservation(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify full 4-tier shipping editing, validation rejections, Cart/COD/Razorpay/Buy Now sync, and historical order safety."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_dyn_ship_1")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_secret_dyn_ship_2")

    rzp_calls: list[int] = []

    def fake_rzp_create(*, amount_paise: int, receipt: str, notes=None):
        rzp_calls.append(amount_paise)
        return {"id": f"order_dyn_{len(rzp_calls)}", "amount": amount_paise, "currency": "INR"}

    monkeypatch.setattr("app.services.order_service.create_razorpay_gateway_order", fake_rzp_create)

    cat = Category(name="Grocery", slug="grocery-dyn-ship", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.flush()
    re1 = Product(
        category_id=cat.id,
        name="Re1 Staple",
        slug="re1-staple-ship",
        sku="SHP-1RS",
        original_price=Decimal("2.00"),
        discounted_price=Decimal("1.00"),
        stock_quantity=5000,
        is_active=True,
    )
    re50 = Product(
        category_id=cat.id,
        name="Re50 Pack",
        slug="re50-pack-ship",
        sku="SHP-50RS",
        original_price=Decimal("60.00"),
        discounted_price=Decimal("50.00"),
        stock_quantity=500,
        is_active=True,
    )
    db_session.add_all([re1, re50])
    db_session.commit()

    cust = _register_customer(client, email="kavya@example.com", mobile="9111222333", name="Kavya Joshi")
    admin_headers = _login_admin(client)

    # 1. Place a historical COD order under DEFAULT shipping rules (₹120 -> shipping ₹9, total ₹129)
    _add_to_cart_exact(client, cust["headers"], re1.id, 120)
    hist_res = client.post(
        "/api/orders/checkout",
        json={"address_id": cust["address_id"], "payment_method": "cod"},
        headers=cust["headers"],
    )
    assert hist_res.status_code == 201
    hist_order_id = hist_res.json()["id"]
    assert Decimal(hist_res.json()["shipping_charge"]) == Decimal("9.00")
    assert Decimal(hist_res.json()["total_amount"]) == Decimal("129.00")

    # 2. Invalid shipping configurations rejected cleanly
    invalid_payloads = [
        # Negative charge
        {
            "minimum_order_amount": "200.00",
            "shipping_tier1_min": "200.00", "shipping_tier1_max": "300.00", "shipping_tier1_charge": "-5.00",
            "shipping_tier2_min": "300.00", "shipping_tier2_max": "500.00", "shipping_tier2_charge": "20.00",
            "shipping_tier3_min": "500.00", "shipping_tier3_max": "700.00", "shipping_tier3_charge": "30.00",
            "shipping_tier4_min": "700.00", "shipping_tier4_charge": "50.00",
        },
        # Minimum order amount mismatch with Tier 1 min
        {
            "minimum_order_amount": "150.00",
            "shipping_tier1_min": "200.00", "shipping_tier1_max": "300.00", "shipping_tier1_charge": "10.00",
            "shipping_tier2_min": "300.00", "shipping_tier2_max": "500.00", "shipping_tier2_charge": "20.00",
            "shipping_tier3_min": "500.00", "shipping_tier3_max": "700.00", "shipping_tier3_charge": "30.00",
            "shipping_tier4_min": "700.00", "shipping_tier4_charge": "50.00",
        },
        # Overlapping tier (tier2_min < tier1_max)
        {
            "minimum_order_amount": "200.00",
            "shipping_tier1_min": "200.00", "shipping_tier1_max": "350.00", "shipping_tier1_charge": "10.00",
            "shipping_tier2_min": "300.00", "shipping_tier2_max": "500.00", "shipping_tier2_charge": "20.00",
            "shipping_tier3_min": "500.00", "shipping_tier3_max": "700.00", "shipping_tier3_charge": "30.00",
            "shipping_tier4_min": "700.00", "shipping_tier4_charge": "50.00",
        },
        # Gap between tiers (tier3_min > tier2_max)
        {
            "minimum_order_amount": "200.00",
            "shipping_tier1_min": "200.00", "shipping_tier1_max": "300.00", "shipping_tier1_charge": "10.00",
            "shipping_tier2_min": "300.00", "shipping_tier2_max": "450.00", "shipping_tier2_charge": "20.00",
            "shipping_tier3_min": "500.00", "shipping_tier3_max": "700.00", "shipping_tier3_charge": "30.00",
            "shipping_tier4_min": "700.00", "shipping_tier4_charge": "50.00",
        },
    ]
    for bad in invalid_payloads:
        bad_res = client.put("/api/admin/settings/shipping", json=bad, headers=admin_headers)
        assert bad_res.status_code == 422

    # 3. Admin updates to exact prompt example: min=200, 200-300=10, 300-500=20, 500-700=30, >700=50
    custom_shipping = {
        "minimum_order_amount": "200.00",
        "shipping_tier1_min": "200.00",
        "shipping_tier1_max": "300.00",
        "shipping_tier1_charge": "10.00",
        "shipping_tier2_min": "300.00",
        "shipping_tier2_max": "500.00",
        "shipping_tier2_charge": "20.00",
        "shipping_tier3_min": "500.00",
        "shipping_tier3_max": "700.00",
        "shipping_tier3_charge": "30.00",
        "shipping_tier4_min": "700.00",
        "shipping_tier4_charge": "50.00",
    }
    ok_ship = client.put("/api/admin/settings/shipping", json=custom_shipping, headers=admin_headers)
    assert ok_ship.status_code == 200
    assert Decimal(ok_ship.json()["shipping_tier4_charge"]) == Decimal("50.00")

    # Verify DB persistence & Settings UI display
    db_session.expire_all()
    persisted = db_session.query(StoreSetting).filter(StoreSetting.id == 1).one()
    assert Decimal(persisted.shipping_tier1_charge) == Decimal("10.00")
    assert Decimal(persisted.shipping_tier4_charge) == Decimal("50.00")

    # Verify boundaries across Cart API + UI: 199 (blocked), 200 (10), 300 (10), 301 (20), 500 (20), 501 (30), 700 (30), 701 (50)
    boundary_cases = [
        (199, Decimal("0.00"), False),
        (200, Decimal("10.00"), True),
        (300, Decimal("10.00"), True),
        (301, Decimal("20.00"), True),
        (500, Decimal("20.00"), True),
        (501, Decimal("30.00"), True),
        (700, Decimal("30.00"), True),
        (701, Decimal("50.00"), True),
    ]
    for sub, expected_ship, eligible in boundary_cases:
        _add_to_cart_exact(client, cust["headers"], re1.id, sub)
        cart_json = client.get("/api/cart", headers=cust["headers"]).json()
        assert Decimal(cart_json["shipping_charge"]) == expected_ship
        assert cart_json["meets_minimum_order"] is eligible
        assert Decimal(cart_json["final_amount"]) == Decimal(sub) + expected_ship

    # Buy Now below minimum blocked (3 x 50 = 150 < 200); Buy Now at 600 (12 x 50) uses Tier 3 (₹30 shipping = ₹630)
    bn_low = client.post(
        "/api/orders/checkout",
        json={
            "address_id": cust["address_id"],
            "payment_method": "cod",
            "buy_now_product_id": re50.id,
            "buy_now_quantity": 3,
        },
        headers=cust["headers"],
    )
    assert bn_low.status_code == 400
    assert "₹200" in bn_low.json()["detail"]

    bn_ok = client.post(
        "/api/orders/checkout",
        json={
            "address_id": cust["address_id"],
            "payment_method": "cod",
            "buy_now_product_id": re50.id,
            "buy_now_quantity": 12,
        },
        headers=cust["headers"],
    )
    assert bn_ok.status_code == 201
    assert Decimal(bn_ok.json()["subtotal"]) == Decimal("600.00")
    assert Decimal(bn_ok.json()["shipping_charge"]) == Decimal("30.00")
    assert Decimal(bn_ok.json()["total_amount"]) == Decimal("630.00")

    # Razorpay uses updated Tier 4 shipping rules cleanly (cart still has ₹701 -> +₹50 = ₹751 = 75100 paise)
    rzp_res = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": cust["address_id"]},
        headers=cust["headers"],
    )
    assert rzp_res.status_code == 201
    assert rzp_calls[-1] == 75100

    # Cart & Checkout HTML pages show live dynamic shipping conditions without hardcoded values
    cart_html = client.get("/cart").text
    assert "Current Shipping Conditions" in cart_html
    assert "₹50" in cart_html
    chk_html = client.get("/checkout").text
    assert "Current Shipping Conditions" in chk_html

    # Historical order placed under old rules retains its original ₹9 shipping & ₹129 total
    db_session.expire_all()
    hist_after = db_session.query(Order).filter(Order.id == hist_order_id).one()
    assert Decimal(hist_after.shipping_charge) == Decimal("9.00")
    assert Decimal(hist_after.total_amount) == Decimal("129.00")

    # Admin Reset to Default Values restores ₹100 / ₹9 / ₹19 / ₹29 / ₹39 cleanly
    reset_ship = client.post("/api/admin/settings/shipping/reset", headers=admin_headers)
    assert reset_ship.status_code == 200
    assert Decimal(reset_ship.json()["minimum_order_amount"]) == Decimal("100.00")
    assert Decimal(reset_ship.json()["shipping_tier1_charge"]) == Decimal("9.00")
    assert Decimal(reset_ship.json()["shipping_tier4_charge"]) == Decimal("39.00")
