"""Phase 17 comprehensive tests for all 7 Apna Market enhancement features."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

import app.services.return_service as return_service_module
from app.config import settings
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import InventoryTransaction, Product
from app.models.returns import ReturnHistory, ReturnRequest
from app.models.shop import Shop
from app.models.user import Address, AdminSession, AdminUser, User
from app.utils.security import (
    ADMIN_COOKIE_NAME,
    ADMIN_REFRESH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    create_access_token,
)
from tests.conftest import extract_last_otp


def _make_png_bytes(color=(37, 99, 235)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _admin_headers(client: TestClient) -> dict[str, str]:
    r = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_customer(
    client: TestClient,
    *,
    name: str,
    email: str,
    mobile: str,
    password: str = "CustomerPass1",
) -> dict:
    assert (
        client.post(
            "/api/auth/register",
            json={
                "full_name": name,
                "email": email,
                "mobile_number": mobile,
                "password": password,
                "confirm_password": password,
            },
        ).status_code
        == 201
    )
    otp = extract_last_otp(email)
    assert client.post("/api/auth/verify-email", json={"email": email, "otp": otp}).status_code == 200
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()


def _create_approved_shopkeeper_and_shop(
    client: TestClient,
    admin_hdrs: dict[str, str],
    *,
    email: str,
    mobile: str,
    business_name: str,
    shop_name: str,
    category_id: int,
) -> dict:
    reg = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": f"Owner {business_name}",
            "email": email,
            "mobile_number": mobile,
            "password": "VendorPass1",
            "confirm_password": "VendorPass1",
            "business_name": business_name,
            "preferred_category_id": category_id,
        },
    )
    assert reg.status_code == 201
    sk_id = reg.json()["shopkeeper"]["id"]
    otp = extract_last_otp(email)
    assert (
        client.post("/api/shopkeeper/auth/verify-email", json={"email": email, "otp": otp}).status_code
        == 200
    )
    assert (
        client.patch(f"/api/admin/shopkeepers/{sk_id}/approve", headers=admin_hdrs).status_code == 200
    )
    login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": email, "password": "VendorPass1"},
    )
    assert login.status_code == 200
    sk_hdrs = {"Authorization": f"Bearer {login.json()['access_token']}"}
    shop_res = client.post(
        "/api/shopkeeper/shops",
        json={"name": shop_name, "category_id": category_id, "description": f"{shop_name} desc"},
        headers=sk_hdrs,
    )
    assert shop_res.status_code == 201
    return {
        "sk_id": sk_id,
        "headers": sk_hdrs,
        "shop": shop_res.json(),
        "token": login.json()["access_token"],
    }


def test_feature1_and_feature2_support_dropdown_and_compact_category_shops(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify Customer Support dropdown order preserved & Category page renders compact shop cards."""
    admin_hdrs = _admin_headers(client)
    cat = Category(name="Grocery", slug="grocery-p17", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.commit()
    db_session.refresh(cat)

    s1 = Shop(
        name="Apna Super Kirana",
        slug="apna-super-kirana",
        category_id=cat.id,
        approval_status="approved",
        is_active=True,
    )
    s2 = Shop(
        name="Fresh Grain Mart",
        slug="fresh-grain-mart",
        category_id=cat.id,
        approval_status="approved",
        is_active=True,
    )
    s3 = Shop(
        name="Suspended Store",
        slug="suspended-store-p17",
        category_id=cat.id,
        approval_status="suspended",
        is_active=True,
    )
    db_session.add_all([s1, s2, s3])
    db_session.commit()

    # Guest /support redirects cleanly
    assert client.get("/support", follow_redirects=False).headers["location"].startswith("/login?next=")

    _create_customer(client, name="Riya Customer", email="riya-p17@example.com", mobile="9888100001")
    home_html = client.get("/").text
    # Dropdown order: My Profile -> My Orders -> Saved Wishlist -> Customer Support -> Logout
    dropdown_html = home_html[home_html.index('class="profile-dropdown"') :]
    idx_prof = dropdown_html.index('href="/profile"')
    idx_ord = dropdown_html.index('href="/my-orders"')
    idx_wish = dropdown_html.index('href="/wishlist"')
    idx_supp = dropdown_html.index('href="/support"')
    idx_out = dropdown_html.index('id="nav-logout-btn"')
    assert idx_prof < idx_ord < idx_wish < idx_supp < idx_out

    # Category page uses compact shop layout matching homepage Shop by Store
    cat_html = client.get(f"/categories/{cat.id}").text
    assert 'class="category-showcase shop-showcase shop-showcase-compact"' in cat_html
    assert 'class="shops-compact-row shops-compact-category"' in cat_html
    assert cat_html.count('class="shop-compact-card"') == 2
    assert 'class="shop-tile"' not in cat_html
    assert "Apna Super Kirana" in cat_html
    assert "Fresh Grain Mart" in cat_html
    assert "Suspended Store" not in cat_html

    # Shop search filter works cleanly
    search_cat_html = client.get(f"/categories/{cat.id}?shop_q=Grain").text
    assert search_cat_html.count('class="shop-compact-card"') == 1
    assert "Fresh Grain Mart" in search_cat_html


def test_feature3_admin_shopkeeper_orders_toggle_and_enforcement(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify Admin can toggle Shopkeeper Shop Orders and disabled state blocks UI + APIs with 403."""
    admin_hdrs = _admin_headers(client)
    cat = Category(name="Hardware", slug="hw-p17", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.commit()
    db_session.refresh(cat)

    sk = _create_approved_shopkeeper_and_shop(
        client,
        admin_hdrs,
        email="sk-orders@example.com",
        mobile="9888100002",
        business_name="OrderVendor",
        shop_name="Order Vendor Shop",
        category_id=cat.id,
    )
    prod = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat.id,
            "shop_id": sk["shop"]["id"],
            "name": "Steel Hammer",
            "original_price": "300.00",
            "discounted_price": "220.00",
            "stock_quantity": 10,
            "return_policy": "returnable",
        },
        headers=sk["headers"],
    ).json()

    # Customer places order
    client.cookies.clear()
    cust = _create_customer(client, name="Buyer P17", email="buyer-p17@example.com", mobile="9888100003")
    cust_hdrs = {"Authorization": f"Bearer {cust['access_token']}"}
    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Buyer P17",
            "mobile_number": "9888100003",
            "address_line1": "12 MG Road",
            "city": "Pune",
            "state": "Maharashtra",
            "pincode": "411001",
            "is_default": True,
        },
        headers=cust_hdrs,
    ).json()
    client.post(
        "/api/cart/items",
        json={"product_id": prod["id"], "quantity": 1},
        headers=cust_hdrs,
    )
    ord_resp = client.post(
        "/api/orders/checkout",
        json={"address_id": addr["id"], "payment_method": "cod"},
        headers=cust_hdrs,
    )
    assert ord_resp.status_code == 201
    order_id = ord_resp.json()["id"]

    # Initially enabled: shopkeeper sees Shop Orders sidebar + API 200
    sk_dash = client.get("/shopkeeper/dashboard", headers=sk["headers"]).text
    assert 'href="/shopkeeper/orders"' in sk_dash
    assert client.get("/shopkeeper/orders", headers=sk["headers"]).status_code == 200
    assert client.get("/api/shopkeeper/orders", headers=sk["headers"]).status_code == 200

    # Admin Settings UI renders toggle & confirmation modal
    admin_settings_html = client.get("/admin/settings", headers=admin_hdrs).text
    assert "Shopkeeper Shop Orders" in admin_settings_html
    assert "shopkeeper-orders-confirm-modal" in admin_settings_html

    # Unauthorized non-admin cannot toggle setting
    assert (
        client.put(
            "/api/admin/settings",
            json={"shopkeeper_orders_enabled": False},
            headers=sk["headers"],
        ).status_code
        == 403
    )

    # Admin disables Shopkeeper Shop Orders
    upd = client.put(
        "/api/admin/settings",
        json={"shopkeeper_orders_enabled": False},
        headers=admin_hdrs,
    )
    assert upd.status_code == 200 and upd.json()["shopkeeper_orders_enabled"] is False

    # Sidebar hides link, manual URL gets 403, all API endpoints return 403
    sk_dash_off = client.get("/shopkeeper/dashboard", headers=sk["headers"]).text
    assert 'href="/shopkeeper/orders"' not in sk_dash_off
    sk_page_off = client.get("/shopkeeper/orders", headers=sk["headers"])
    assert sk_page_off.status_code == 403
    assert "Shop Orders functionality is currently disabled by Admin." in sk_page_off.text

    for method, url, kwargs in (
        ("GET", "/api/shopkeeper/orders", {}),
        ("GET", f"/api/shopkeeper/orders/{order_id}", {}),
        ("POST", f"/api/shopkeeper/orders/{order_id}/send-delivery-otp", {}),
        ("PATCH", f"/api/shopkeeper/orders/{order_id}/status", {"json": {"order_status": "processing"}}),
    ):
        resp = client.request(method, url, headers=sk["headers"], **kwargs)
        assert resp.status_code == 403
        assert "Shop Orders functionality is currently disabled by Admin." in resp.text

    # Customer My Orders and Admin Order Management remain unaffected
    assert client.get(f"/api/orders/{order_id}", headers=cust_hdrs).status_code == 200
    assert client.get("/api/admin/orders", headers=admin_hdrs).status_code == 200

    # Admin re-enables -> access restored cleanly
    assert (
        client.put(
            "/api/admin/settings",
            json={"shopkeeper_orders_enabled": True},
            headers=admin_hdrs,
        ).status_code
        == 200
    )
    assert client.get("/api/shopkeeper/orders", headers=sk["headers"]).status_code == 200


def test_feature4_order_cancellation_restriction_and_admin_warnings(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify pending/confirmed allow customer cancellation, processing+ lock cancellation on backend & UI."""
    admin_hdrs = _admin_headers(client)
    cat = Category(name="Gifts", slug="gifts-p17", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.flush()
    prod = Product(
        category_id=cat.id,
        name="Gift Hamper Deluxe",
        slug="gift-hamper-p17",
        sku="GFT-P17-1",
        original_price=Decimal("400.00"),
        discounted_price=Decimal("300.00"),
        stock_quantity=20,
        is_active=True,
    )
    db_session.add(prod)
    db_session.commit()
    db_session.refresh(prod)

    client.cookies.clear()
    cust = _create_customer(client, name="Cancel User", email="cancel-p17@example.com", mobile="9888100004")
    cust_hdrs = {"Authorization": f"Bearer {cust['access_token']}"}
    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Cancel User",
            "mobile_number": "9888100004",
            "address_line1": "22 Link Rd",
            "city": "Pune",
            "state": "Maharashtra",
            "pincode": "411002",
            "is_default": True,
        },
        headers=cust_hdrs,
    ).json()

    # Order 1: confirmed -> can be cancelled
    client.post("/api/cart/items", json={"product_id": prod.id, "quantity": 1}, headers=cust_hdrs)
    o1 = client.post("/api/orders/checkout", json={"address_id": addr["id"], "payment_method": "cod"}, headers=cust_hdrs).json()
    assert client.post(f"/api/orders/{o1['id']}/cancel", json={"reason": "Changed mind"}, headers=cust_hdrs).status_code == 200
    assert (
        client.post(f"/api/orders/{o1['id']}/cancel", json={"reason": "Retry"}, headers=cust_hdrs).status_code
        == 400
    )

    # Order 2: moved to processing -> backend blocks cancellation
    client.post("/api/cart/items", json={"product_id": prod.id, "quantity": 1}, headers=cust_hdrs)
    o2 = client.post("/api/orders/checkout", json={"address_id": addr["id"], "payment_method": "cod"}, headers=cust_hdrs).json()
    assert (
        client.patch(
            f"/api/admin/orders/{o2['id']}/status",
            json={"order_status": "processing"},
            headers=admin_hdrs,
        ).status_code
        == 200
    )
    cancel_proc = client.post(
        f"/api/orders/{o2['id']}/cancel",
        json={"reason": "Too late"},
        headers=cust_hdrs,
    )
    assert cancel_proc.status_code == 400
    assert "no longer be cancelled" in cancel_proc.json()["detail"]

    # My Orders UI hides Cancel button on processing/delivered and displays locked status message
    orders_html = client.get("/my-orders", headers=cust_hdrs).text
    assert f"cancelOrder({o2['id']})" not in orders_html
    assert "can no longer be cancelled because it has entered processing or a later stage" in orders_html

    # Shipped / delivered also rejected by backend
    assert (
        client.patch(
            f"/api/admin/orders/{o2['id']}/status",
            json={"order_status": "shipped"},
            headers=admin_hdrs,
        ).status_code
        == 200
    )
    assert (
        client.post(f"/api/orders/{o2['id']}/cancel", json={"reason": "Late"}, headers=cust_hdrs).status_code
        == 400
    )

    # Admin orders template contains exact confirmation & processing warning modal texts
    admin_ord_html = client.get("/admin/orders", headers=admin_hdrs).text
    assert "Confirm Order?" in admin_ord_html
    assert "Once the order enters Processing, the customer will no longer be able to cancel it." in admin_ord_html
    assert "Moving this order to Processing will prevent the customer from cancelling it." in admin_ord_html

    # Other customer cannot cancel someone else's pending/confirmed order
    other_cust = _create_customer(client, name="Other", email="other-p17@example.com", mobile="9888100005")
    client.cookies.clear()
    other_hdrs = {"Authorization": f"Bearer {other_cust['access_token']}"}
    assert (
        client.post(f"/api/orders/{o2['id']}/cancel", json={"reason": "IDOR"}, headers=other_hdrs).status_code
        == 404
    )


def test_feature5_complete_returns_refunds_partial_window_and_inventory(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify return policy snapshots, partial returns, window check, shopkeeper RBAC, restock & COD/Razorpay refunds."""
    admin_hdrs = _admin_headers(client)
    cat = Category(name="Grocery", slug="grc-ret-p17", display_order=1, is_active=True)
    db_session.add(cat)
    db_session.commit()
    db_session.refresh(cat)

    sk1 = _create_approved_shopkeeper_and_shop(
        client,
        admin_hdrs,
        email="ret-sk1@example.com",
        mobile="9888200001",
        business_name="RetVendor1",
        shop_name="Fresh Ret Store",
        category_id=cat.id,
    )
    sk2 = _create_approved_shopkeeper_and_shop(
        client,
        admin_hdrs,
        email="ret-sk2@example.com",
        mobile="9888200002",
        business_name="RetVendor2",
        shop_name="Other Vendor Store",
        category_id=cat.id,
    )

    prod_ret = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat.id,
            "shop_id": sk1["shop"]["id"],
            "name": "Organic Honey Jar",
            "original_price": "200.00",
            "discounted_price": "150.00",
            "stock_quantity": 10,
            "return_policy": "returnable",
        },
        headers=sk1["headers"],
    ).json()
    assert prod_ret["return_policy"] == "returnable"

    prod_nonret = client.post(
        "/api/shopkeeper/products",
        json={
            "category_id": cat.id,
            "shop_id": sk1["shop"]["id"],
            "name": "Fresh Leafy Coriander",
            "original_price": "120.00",
            "discounted_price": "100.00",
            "stock_quantity": 10,
        },
        headers=sk1["headers"],
    ).json()
    assert prod_nonret["return_policy"] == "non_returnable"

    # Cross-vendor cannot alter sk1's product return_policy
    assert (
        client.put(
            f"/api/shopkeeper/products/{prod_ret['id']}",
            json={"return_policy": "non_returnable"},
            headers=sk2["headers"],
        ).status_code
        == 403
    )

    # Customer detail page shows badge
    detail_ret = client.get(f"/products/{prod_ret['id']}").text
    assert "Returnable" in detail_ret
    detail_nonret = client.get(f"/products/{prod_nonret['id']}").text
    assert "Non-Returnable" in detail_nonret

    # Customer places a COD order with qty=3 returnable + qty=1 non-returnable
    cust = _create_customer(client, name="Ret Customer", email="retcust@example.com", mobile="9888200003")
    other_cust = _create_customer(client, name="Outsider", email="outsider-ret@example.com", mobile="9888200004")
    client.cookies.clear()
    cust_hdrs = {"Authorization": f"Bearer {cust['access_token']}"}
    outsider_hdrs = {"Authorization": f"Bearer {other_cust['access_token']}"}

    addr = client.post(
        "/api/profile/addresses",
        json={
            "full_name": "Ret Customer",
            "mobile_number": "9888200003",
            "address_line1": "88 Return Ave",
            "city": "Pune",
            "state": "Maharashtra",
            "pincode": "411005",
            "is_default": True,
        },
        headers=cust_hdrs,
    ).json()
    client.post("/api/cart/items", json={"product_id": prod_ret["id"], "quantity": 3}, headers=cust_hdrs)
    client.post("/api/cart/items", json={"product_id": prod_nonret["id"], "quantity": 1}, headers=cust_hdrs)
    cod_order = client.post(
        "/api/orders/checkout",
        json={"address_id": addr["id"], "payment_method": "cod"},
        headers=cust_hdrs,
    ).json()
    item_ret = next(i for i in cod_order["items"] if i["product_id"] == prod_ret["id"])
    item_nonret = next(i for i in cod_order["items"] if i["product_id"] == prod_nonret["id"])
    assert item_ret["return_policy_snapshot"] == "returnable"
    assert item_nonret["return_policy_snapshot"] == "non_returnable"

    # Mutate product return_policy AFTER order placed -> snapshot on existing order stays preserved!
    assert (
        client.put(
            f"/api/shopkeeper/products/{prod_ret['id']}",
            json={"return_policy": "non_returnable"},
            headers=sk1["headers"],
        ).status_code
        == 200
    )

    # Cannot request return before delivered
    assert (
        client.post(
            "/api/returns",
            json={
                "order_id": cod_order["id"],
                "order_item_id": item_ret["id"],
                "quantity": 1,
                "reason": "damaged_product",
            },
            headers=cust_hdrs,
        ).status_code
        == 400
    )

    # Progress order to Delivered using OTP
    assert client.patch(f"/api/admin/orders/{cod_order['id']}/status", json={"order_status": "processing"}, headers=admin_hdrs).status_code == 200
    assert client.patch(f"/api/admin/orders/{cod_order['id']}/status", json={"order_status": "shipped"}, headers=admin_hdrs).status_code == 200
    otp_send = client.post(f"/api/admin/orders/{cod_order['id']}/send-delivery-otp", headers=admin_hdrs)
    assert otp_send.status_code == 200
    cust_orders = client.get("/api/orders", headers=cust_hdrs).json()
    deliv_otp = cust_orders[0]["delivery_otp"]
    assert (
        client.patch(
            f"/api/admin/orders/{cod_order['id']}/status",
            json={"order_status": "delivered", "delivery_otp": deliv_otp},
            headers=admin_hdrs,
        ).status_code
        == 200
    )

    # Non-returnable item cannot be returned even after delivery
    nonret_try = client.post(
        "/api/returns",
        json={
            "order_id": cod_order["id"],
            "order_item_id": item_nonret["id"],
            "quantity": 1,
            "reason": "other",
        },
        headers=cust_hdrs,
    )
    assert nonret_try.status_code == 400 and "Non-Returnable" in nonret_try.json()["detail"]

    # Exceeding purchased quantity blocked
    assert (
        client.post(
            "/api/returns",
            json={
                "order_id": cod_order["id"],
                "order_item_id": item_ret["id"],
                "quantity": 4,
                "reason": "damaged_product",
            },
            headers=cust_hdrs,
        ).status_code
        == 400
    )

    # Outsider cannot return customer's item
    assert (
        client.post(
            "/api/returns",
            json={
                "order_id": cod_order["id"],
                "order_item_id": item_ret["id"],
                "quantity": 1,
                "reason": "damaged_product",
            },
            headers=outsider_hdrs,
        ).status_code
        == 404
    )

    # Partial return of 1 out of 3 with evidence image works! (Refund = ₹150.00, excludes shipping!)
    r1_resp = client.post(
        "/api/returns",
        data={
            "order_id": str(cod_order["id"]),
            "order_item_id": str(item_ret["id"]),
            "quantity": "1",
            "reason": "damaged_product",
            "description": "Jar cap cracked on arrival",
        },
        files=[("evidence_images", ("crack.png", _make_png_bytes(), "image/png"))],
        headers=cust_hdrs,
    )
    assert r1_resp.status_code == 201
    r1 = r1_resp.json()
    assert r1["quantity"] == 1
    assert Decimal(r1["refund_amount"]) == Decimal("150.00")
    assert len(r1["evidence_images"]) == 1 and "/uploads/returns/" in r1["evidence_images"][0]
    assert r1["status"] == "requested"

    # Duplicate active return on same item blocked
    assert (
        client.post(
            "/api/returns",
            json={
                "order_id": cod_order["id"],
                "order_item_id": item_ret["id"],
                "quantity": 1,
                "reason": "defective_product",
            },
            headers=cust_hdrs,
        ).status_code
        == 409
    )

    # Shopkeeper sees their return (cannot see other shopkeeper's, cannot approve/reject/refund -> 403)
    assert len(client.get("/api/shopkeeper/returns", headers=sk1["headers"]).json()) == 1
    assert len(client.get("/api/shopkeeper/returns", headers=sk2["headers"]).json()) == 0
    assert (
        client.post(f"/api/shopkeeper/returns/{r1['id']}/approve", headers=sk1["headers"]).status_code
        == 403
    )
    assert (
        client.post(f"/api/shopkeeper/returns/{r1['id']}/refund", headers=sk1["headers"]).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/shopkeeper/returns/{r1['id']}/note",
            json={"note": "Other vendor peek"},
            headers=sk2["headers"],
        ).status_code
        == 403
    )

    # Stock before receiving damaged item (10 - 3 = 7)
    db_session.expire_all()
    assert db_session.get(Product, prod_ret["id"]).stock_quantity == 7

    # Admin approves -> Shopkeeper prepares pickup & marks item received DAMAGED -> stock stays 7!
    assert client.post(f"/api/admin/returns/{r1['id']}/approve", json={"note": "Approved"}, headers=admin_hdrs).status_code == 200
    assert client.post(f"/api/shopkeeper/returns/{r1['id']}/prepare-pickup", json={"pickup_partner_note": "Ready"}, headers=sk1["headers"]).status_code == 200
    rcv1 = client.post(
        f"/api/shopkeeper/returns/{r1['id']}/receive",
        json={"item_condition": "damaged", "note": "Jar leaking"},
        headers=sk1["headers"],
    )
    assert rcv1.status_code == 200
    assert rcv1.json()["restocked"] is False
    db_session.expire_all()
    assert db_session.get(Product, prod_ret["id"]).stock_quantity == 7

    # Duplicate receive rejected
    assert (
        client.post(
            f"/api/admin/returns/{r1['id']}/receive",
            json={"item_condition": "restockable"},
            headers=admin_hdrs,
        ).status_code
        == 409
    )

    # Admin initiates COD UPI refund -> completed
    ref1 = client.post(
        f"/api/admin/returns/{r1['id']}/refund",
        json={
            "refund_method": "cod_upi",
            "refund_upi_or_bank_details": "retcust@upi",
            "refund_reference": "UTR-998877",
            "mark_completed": True,
        },
        headers=admin_hdrs,
    )
    assert ref1.status_code == 200
    assert ref1.json()["status"] == "refunded"
    assert ref1.json()["refund_status"] == "completed"
    # Shopkeeper API strips customer UPI/bank payout details
    sk_ret_view = client.get("/api/shopkeeper/returns", headers=sk1["headers"]).json()[0]
    assert sk_ret_view["refund_upi_or_bank_details"] is None

    # Duplicate refund blocked with 409 Conflict!
    assert (
        client.post(
            f"/api/admin/returns/{r1['id']}/refund",
            json={"refund_method": "cod_cash"},
            headers=admin_hdrs,
        ).status_code
        == 409
    )

    # Partial return #2 for remaining 2 units, restockable -> stock restores 7 -> 9 cleanly once!
    r2_resp = client.post(
        "/api/returns",
        json={
            "order_id": cod_order["id"],
            "order_item_id": item_ret["id"],
            "quantity": 2,
            "reason": "wrong_product",
        },
        headers=cust_hdrs,
    )
    assert r2_resp.status_code == 201
    r2 = r2_resp.json()
    assert Decimal(r2["refund_amount"]) == Decimal("300.00")
    assert client.post(f"/api/admin/returns/{r2['id']}/approve", json={}, headers=admin_hdrs).status_code == 200
    rcv2 = client.post(
        f"/api/admin/returns/{r2['id']}/receive",
        json={"item_condition": "restockable", "note": "Sealed jars"},
        headers=admin_hdrs,
    )
    assert rcv2.status_code == 200 and rcv2.json()["restocked"] is True
    db_session.expire_all()
    assert db_session.get(Product, prod_ret["id"]).stock_quantity == 9

    # Further return request beyond total qty (1+2 = 3) blocked
    assert (
        client.post(
            "/api/returns",
            json={
                "order_id": cod_order["id"],
                "order_item_id": item_ret["id"],
                "quantity": 1,
                "reason": "other",
            },
            headers=cust_hdrs,
        ).status_code
        == 409
    )

    # My Order History renders return card and timeline cleanly + translated in Hindi
    my_ord_hi = client.get("/my-orders", headers={**cust_hdrs, "X-Language": "hi"}, cookies={"am_lang": "hi"}).text
    assert r1["return_number"] in my_ord_hi
    assert "रिटर्न और रिफ़ंड अनुरोध" in my_ord_hi

    # Razorpay delivered order + return refund flow (handles gateway failure AND verified success safely)
    rzp_order = Order(
        order_number="AM-RZP-RET-1",
        user_id=cod_order["user_id"],
        shipping_full_name="Ret Customer",
        shipping_mobile="9888200003",
        shipping_address_line1="88 Return Ave",
        shipping_city="Pune",
        shipping_state="Maharashtra",
        shipping_pincode="411005",
        payment_method="razorpay",
        order_status="delivered",
        payment_status="paid",
        subtotal_mrp=Decimal("200.00"),
        discount_amount=Decimal("50.00"),
        subtotal=Decimal("150.00"),
        shipping_charge=Decimal("19.00"),
        total_amount=Decimal("169.00"),
        delivered_at=datetime.now(timezone.utc),
    )
    db_session.add(rzp_order)
    db_session.flush()
    rzp_oi = OrderItem(
        order_id=rzp_order.id,
        product_id=prod_ret["id"],
        shop_id=sk1["shop"]["id"],
        shop_name=sk1["shop"]["name"],
        product_name=prod_ret["name"],
        product_sku=prod_ret["sku"],
        quantity=1,
        original_unit_price=Decimal("200.00"),
        unit_price=Decimal("150.00"),
        line_total=Decimal("150.00"),
        item_status="delivered",
        return_policy_snapshot="returnable",
    )
    db_session.add(rzp_oi)
    db_session.add(
        Payment(
            order_id=rzp_order.id,
            user_id=cod_order["user_id"],
            gateway="razorpay",
            payment_method="online",
            amount=Decimal("169.00"),
            currency="INR",
            status="captured",
            gateway_order_id="order_test_ret1",
            gateway_payment_id="pay_test_ret1",
        )
    )
    db_session.commit()
    db_session.refresh(rzp_oi)

    r3 = client.post(
        "/api/returns",
        json={
            "order_id": rzp_order.id,
            "order_item_id": rzp_oi.id,
            "quantity": 1,
            "reason": "defective_product",
        },
        headers=cust_hdrs,
    ).json()
    assert client.post(f"/api/admin/returns/{r3['id']}/approve", json={}, headers=admin_hdrs).status_code == 200
    assert client.post(f"/api/admin/returns/{r3['id']}/receive", json={"item_condition": "damaged"}, headers=admin_hdrs).status_code == 200

    # Mock Razorpay failure first -> stays failed, does NOT mark refunded
    def _fail_refund(**kwargs):
        raise RuntimeError("Gateway timeout")

    monkeypatch.setattr(return_service_module, "create_razorpay_gateway_refund", _fail_refund)
    fail_res = client.post(
        f"/api/admin/returns/{r3['id']}/refund",
        json={"refund_method": "razorpay"},
        headers=admin_hdrs,
    )
    assert fail_res.status_code == 502
    db_session.expire_all()
    assert db_session.get(ReturnRequest, r3["id"]).refund_status == "failed"

    # Mock verified Razorpay success -> processed & duplicate attempt returns 409
    monkeypatch.setattr(
        return_service_module,
        "create_razorpay_gateway_refund",
        lambda **kwargs: {"id": "rfnd_rzp_ok_1", "status": "processed", "amount": kwargs["amount_paise"]},
    )
    ok_res = client.post(
        f"/api/admin/returns/{r3['id']}/refund",
        json={"refund_method": "razorpay"},
        headers=admin_hdrs,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "refunded"
    assert ok_res.json()["refund_reference"] == "rfnd_rzp_ok_1"
    assert (
        client.post(
            f"/api/admin/returns/{r3['id']}/refund",
            json={"refund_method": "razorpay"},
            headers=admin_hdrs,
        ).status_code
        == 409
    )

    # Return window expiry enforcement check
    expired_order = db_session.get(Order, rzp_order.id)
    expired_order.delivered_at = datetime.now(timezone.utc) - timedelta(days=20)
    db_session.commit()
    r_exp = OrderItem(
        order_id=rzp_order.id,
        product_id=prod_ret["id"],
        shop_id=sk1["shop"]["id"],
        shop_name=sk1["shop"]["name"],
        product_name=prod_ret["name"],
        product_sku=prod_ret["sku"],
        quantity=1,
        original_unit_price=Decimal("200.00"),
        unit_price=Decimal("150.00"),
        line_total=Decimal("150.00"),
        item_status="delivered",
        return_policy_snapshot="returnable",
    )
    db_session.add(r_exp)
    db_session.commit()
    win_err = client.post(
        "/api/returns",
        json={
            "order_id": rzp_order.id,
            "order_item_id": r_exp.id,
            "quantity": 1,
            "reason": "other",
        },
        headers=cust_hdrs,
    )
    assert win_err.status_code == 400 and "expired" in win_err.json()["detail"].lower()


def test_feature6_and_feature7_default_login_entry_and_persistent_admin_sessions(
    client: TestClient, db_session: Session, admin_account
) -> None:
    """Verify guest '/' -> '/login', role-based '/' redirects, and Admin persistent refresh/logout revocation."""
    # 1. Guest '/' -> 302 '/login' with no-store headers
    root_guest = client.get("/", follow_redirects=False)
    assert root_guest.status_code == 302
    assert root_guest.headers["location"] == "/login"
    assert "no-store" in root_guest.headers.get("cache-control", "")

    # 2. Admin login creates AdminSession & HttpOnly am_admin_refresh cookie, '/' redirects Admin -> /admin/dashboard
    adm_login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert adm_login.status_code == 200
    adm_access = adm_login.json()["access_token"]
    adm_refresh = client.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    assert adm_refresh

    root_admin = client.get("/", follow_redirects=False)
    assert root_admin.status_code == 302 and root_admin.headers["location"] == "/admin/dashboard"

    # Simulate browser restart where access JWT cookie expired/cleared & only HttpOnly refresh cookie remains
    expired_adm_jwt = create_access_token(str(admin_account.id), "admin", expires_minutes=-10)
    client.cookies.delete(ADMIN_COOKIE_NAME)
    client.cookies.set(ADMIN_COOKIE_NAME, expired_adm_jwt, domain="testserver.local")

    dash = client.get("/admin/dashboard", follow_redirects=False)
    assert dash.status_code == 200
    assert "no-store" in dash.headers.get("cache-control", "")
    assert 'data-portal-session="/api/admin/auth/session"' in dash.text
    assert client.get("/api/admin/auth/session").json() == {"authenticated": True}

    # Explicit refresh endpoint rotates refresh token cleanly
    csrf_tok = client.cookies.get(CSRF_COOKIE_NAME)
    ref = client.post("/api/admin/auth/refresh", headers={"X-CSRF-Token": csrf_tok})
    assert ref.status_code == 200
    assert client.cookies.get(ADMIN_REFRESH_COOKIE_NAME) != adm_refresh

    # Admin logout revokes DB session & invalidates old Bearer + refresh token
    out = client.post("/api/admin/auth/logout", headers={"X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME)})
    assert out.status_code == 200
    assert not client.cookies.get(ADMIN_COOKIE_NAME)
    assert not client.cookies.get(ADMIN_REFRESH_COOKIE_NAME)
    db_session.expire_all()
    db_adm_sess = db_session.query(AdminSession).first()
    assert db_adm_sess is not None and db_adm_sess.revoked_at is not None
    assert client.get("/api/admin/auth/me", headers={"Authorization": f"Bearer {adm_access}"}).status_code == 401
    assert client.post("/api/admin/auth/refresh", json={"refresh_token": adm_refresh}).status_code == 401
    assert client.get("/admin/dashboard", follow_redirects=False).headers["location"] == "/admin/login"


def test_alembic_d8f4a2e6b310_migration_preserves_existing_data(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify upgrading c7e3b9a4d210 -> d8f4a2e6b310 preserves existing rows safely and downgrades cleanly."""
    db_file = tmp_path / "phase17_mig.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "c7e3b9a4d210")
    eng = create_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO categories (id, name, slug, display_order, is_active, is_deleted) "
                "VALUES (1, 'Grocery', 'grocery-mig', 1, 1, 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO products (id, category_id, name, slug, sku, original_price, discounted_price, stock_quantity, low_stock_threshold, is_active, is_featured, is_deleted) "
                "VALUES (1, 1, 'Legacy Sugar', 'legacy-sugar', 'SKU-MIG-1', 60.00, 50.00, 12, 5, 1, 0, 0)"
            )
        )

    command.upgrade(cfg, "head")
    with eng.begin() as conn:
        row = conn.execute(text("SELECT name, return_policy FROM products WHERE id = 1")).first()
        assert row == ("Legacy Sugar", "non_returnable")
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(store_settings)")).fetchall()]
        assert "shopkeeper_orders_enabled" in cols
        assert "return_window_days" in cols
        tbls = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()]
        assert "admin_sessions" in tbls
        assert "return_requests" in tbls
        assert "return_status_histories" in tbls

    command.downgrade(cfg, "c7e3b9a4d210")
    command.upgrade(cfg, "head")
    with eng.begin() as conn:
        row_after = conn.execute(text("SELECT name FROM products WHERE id = 1")).first()
        assert row_after == ("Legacy Sugar",)
    eng.dispose()
