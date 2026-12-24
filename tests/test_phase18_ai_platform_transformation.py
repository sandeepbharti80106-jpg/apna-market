"""Phase 18 comprehensive tests for the Apna Market AI Products & Smart Gadgets Platform."""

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

import app.services.ai_service as ai_service_module
from app.models.ai_catalog import (
    AIInteractionLog,
    LaunchInterest,
    NewsletterSubscription,
    ProductFAQ,
    ProductLaunch,
    ProductReview,
    RecentlyViewedProduct,
)
from app.models.brand import Brand
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.shop import Shop
from app.models.user import Address, User
from app.models.warranty import ProductRegistration, WarrantyClaim
from scripts.seed_ai_catalog import seed_ai_catalog
from tests.conftest import extract_last_otp


def _make_png_bytes(color=(2, 132, 199)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _admin_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_customer_token(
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
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()


def _create_vendor_headers(
    client: TestClient,
    admin_hdrs: dict[str, str],
    *,
    email: str,
    mobile: str,
    shop_name: str,
    category_id: int,
) -> dict:
    reg = client.post(
        "/api/shopkeeper/auth/register",
        json={
            "full_name": f"Vendor {shop_name}",
            "email": email,
            "mobile_number": mobile,
            "password": "VendorPass1",
            "confirm_password": "VendorPass1",
            "business_name": f"{shop_name} Biz",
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
        client.patch(
            f"/api/admin/shopkeepers/{sk_id}/approve",
            headers=admin_hdrs,
        ).status_code
        == 200
    )
    login = client.post(
        "/api/shopkeeper/auth/login",
        json={"email": email, "password": "VendorPass1"},
    )
    assert login.status_code == 200
    hdrs = {"Authorization": f"Bearer {login.json()['access_token']}"}
    shop_res = client.post(
        "/api/shopkeeper/shops",
        headers=hdrs,
        json={"name": shop_name, "category_id": category_id, "description": "AI Partner Store"},
    )
    assert shop_res.status_code == 201
    return {"headers": hdrs, "shop": shop_res.json()}


def test_brands_own_vs_third_party_and_shopkeeper_guard(
    client: TestClient, db_session: Session, admin_account
):
    admin_hdrs = _admin_headers(client)
    cat_res = client.post(
        "/api/admin/categories",
        headers=admin_hdrs,
        json={"name": "AI Gadgets", "description": "Smart AI hardware"},
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    own_brand = client.post(
        "/api/admin/brands",
        headers=admin_hdrs,
        json={"name": "Apna Market AI", "is_own_brand": True, "is_active": True},
    )
    assert own_brand.status_code == 201
    own_brand_id = own_brand.json()["id"]

    partner_brand = client.post(
        "/api/admin/brands",
        headers=admin_hdrs,
        json={"name": "NeuroPartner", "is_own_brand": False, "is_active": True},
    )
    assert partner_brand.status_code == 201
    partner_brand_id = partner_brand.json()["id"]

    logo_res = client.post(
        f"/api/admin/brands/{own_brand_id}/logo",
        headers=admin_hdrs,
        files={"file": ("brand.png", _make_png_bytes(), "image/png")},
    )
    assert logo_res.status_code == 200
    assert logo_res.json()["logo_url"].startswith("/uploads/brands/")

    vendor = _create_vendor_headers(
        client,
        admin_hdrs,
        email="vendor18@example.com",
        mobile="9881000018",
        shop_name="NeuroHub Partner",
        category_id=cat_id,
    )

    # Shopkeeper cannot publish own_brand or select is_own_brand brand -> 403
    blocked_origin = client.post(
        "/api/shopkeeper/products",
        headers=vendor["headers"],
        json={
            "category_id": cat_id,
            "shop_id": vendor["shop"]["id"],
            "product_origin": "own_brand",
            "name": "Fake Own Brand Gadget",
            "original_price": "1999.00",
            "discounted_price": "1499.00",
            "stock_quantity": 5,
        },
    )
    assert blocked_origin.status_code == 403

    blocked_brand = client.post(
        "/api/shopkeeper/products",
        headers=vendor["headers"],
        json={
            "category_id": cat_id,
            "shop_id": vendor["shop"]["id"],
            "brand_id": own_brand_id,
            "product_origin": "third_party",
            "name": "Unauthorized Own Brand Pick",
            "original_price": "1999.00",
            "discounted_price": "1499.00",
            "stock_quantity": 5,
        },
    )
    assert blocked_brand.status_code == 403

    # Allowed third-party partner product
    ok_prod = client.post(
        "/api/shopkeeper/products",
        headers=vendor["headers"],
        json={
            "category_id": cat_id,
            "shop_id": vendor["shop"]["id"],
            "brand_id": partner_brand_id,
            "product_origin": "third_party",
            "name": "Partner Edge Sensor",
            "original_price": "2499.00",
            "discounted_price": "1999.00",
            "stock_quantity": 10,
            "ai_capabilities": "Edge motion classification",
            "specifications": [
                {"spec_group": "Connectivity", "spec_key": "Radio", "spec_value": "Matter over Thread", "display_order": 0}
            ],
        },
    )
    assert ok_prod.status_code == 201
    assert ok_prod.json()["product_origin"] == "third_party"

    # Admin creates Own-Brand gadget with specs
    own_prod = client.post(
        "/api/admin/products",
        headers=admin_hdrs,
        json={
            "category_id": cat_id,
            "brand_id": own_brand_id,
            "product_origin": "own_brand",
            "name": "Apna Neural Core One",
            "original_price": "4999.00",
            "discounted_price": "3999.00",
            "stock_quantity": 12,
            "ai_capabilities": "Offline Hindi/English voice control",
            "warranty_months": 24,
            "specifications": [
                {"spec_group": "Compute", "spec_key": "NPU", "spec_value": "4 TOPS Edge Neural Core", "display_order": 0}
            ],
        },
    )
    assert own_prod.status_code == 201
    assert own_prod.json()["is_own_brand"] is True
    assert len(own_prod.json()["specifications"]) == 1

    # Public routes separate origins properly
    our_brand_html = client.get("/our-brand")
    assert our_brand_html.status_code == 200
    assert "Apna Neural Core One" in our_brand_html.text
    assert "Partner Edge Sensor" not in our_brand_html.text

    brands_page = client.get("/brands/apna-market-ai")
    assert brands_page.status_code == 200
    assert "Apna Neural Core One" in brands_page.text


def test_smart_search_compare_reviews_fbt_and_recently_viewed(client: TestClient, db_session: Session):
    seed_stats = seed_ai_catalog(db_session)
    assert seed_stats["new_products_added"] >= 5

    cust_login = _create_customer_token(
        client, name="Riya Tech", email="riya18@example.com", mobile="9881000019"
    )
    cust_hdrs = {"Authorization": f"Bearer {cust_login['access_token']}"}
    cust_id = cust_login["user"]["id"]

    # Smart search searches specs / AI capabilities / brands
    search_npu = client.get("/api/products?q=TOPS")
    assert search_npu.status_code == 200
    names = [p["name"] for p in search_npu.json()["items"]]
    assert "Apna Voice Core Pro AI Hub" in names

    # Compare 2 real products
    p_rows = db_session.query(Product).order_by(Product.id.asc()).limit(3).all()
    p1, p2 = p_rows[0], p_rows[1]
    cmp_api = client.get(f"/api/products/compare?ids={p1.id},{p2.id}")
    assert cmp_api.status_code == 200
    assert len(cmp_api.json()) == 2
    cmp_html = client.get(f"/compare?ids={p1.id},{p2.id}")
    assert cmp_html.status_code == 200
    assert p1.name in cmp_html.text and p2.name in cmp_html.text

    # Too few compare IDs -> 400
    assert client.get(f"/api/products/compare?ids={p1.id}").status_code == 400

    # Product view records RecentlyViewedProduct for authenticated customer
    detail = client.get(f"/products/{p1.id}", headers=cust_hdrs)
    assert detail.status_code == 200
    assert "application/ld+json" in detail.text
    rv = (
        db_session.query(RecentlyViewedProduct)
        .filter(RecentlyViewedProduct.user_id == cust_id, RecentlyViewedProduct.product_id == p1.id)
        .first()
    )
    assert rv is not None

    # Customer review (unverified until delivered order, then verified after)
    rev1 = client.post(
        f"/api/products/{p1.id}/reviews",
        headers=cust_hdrs,
        json={"rating": 4, "title": "Good voice unit", "comment": "Works nicely with local routines."},
    )
    assert rev1.status_code == 201
    assert rev1.json()["is_verified_purchase"] is False

    # Create a real historical delivered order buying p1 and p2 together -> Frequently Bought Together + Verified review
    order = Order(
        order_number="AM-AI-CO-1001",
        user_id=cust_id,
        shipping_full_name="Riya Tech",
        shipping_mobile="9881000019",
        shipping_address_line1="Tech Park",
        shipping_city="Pune",
        shipping_state="MH",
        shipping_pincode="411001",
        payment_method="cod",
        payment_status="paid",
        order_status="delivered",
        subtotal_mrp=Decimal("7798.00"),
        discount_amount=Decimal("0.00"),
        subtotal=Decimal("7798.00"),
        shipping_charge=Decimal("39.00"),
        total_amount=Decimal("7837.00"),
        delivered_at=datetime.now(timezone.utc),
    )
    db_session.add(order)
    db_session.flush()
    db_session.add_all(
        [
            OrderItem(
                order_id=order.id,
                product_id=p1.id,
                product_name=p1.name,
                product_sku=p1.sku,
                original_unit_price=p1.original_price,
                unit_price=p1.discounted_price,
                quantity=1,
                line_total=p1.discounted_price,
                return_policy_snapshot="returnable",
                item_status="delivered",
            ),
            OrderItem(
                order_id=order.id,
                product_id=p2.id,
                product_name=p2.name,
                product_sku=p2.sku,
                original_unit_price=p2.original_price,
                unit_price=p2.discounted_price,
                quantity=1,
                line_total=p2.discounted_price,
                return_policy_snapshot="returnable",
                item_status="delivered",
            ),
        ]
    )
    db_session.commit()

    rev2 = client.post(
        f"/api/products/{p1.id}/reviews",
        headers=cust_hdrs,
        json={"rating": 5, "title": "Verified Buyer", "comment": "Zero drop over Wi-Fi after firmware update."},
    )
    assert rev2.status_code == 201
    assert rev2.json()["is_verified_purchase"] is True

    detail_after = client.get(f"/products/{p1.id}")
    assert detail_after.status_code == 200
    assert "Frequently Bought Together" in detail_after.text
    assert p2.name in detail_after.text


def test_innovation_lab_newsletter_and_knowledge_base(
    client: TestClient, db_session: Session, admin_account
):
    admin_hdrs = _admin_headers(client)
    seed_ai_catalog(db_session)

    launch_res = client.post(
        "/api/admin/launches",
        headers=admin_hdrs,
        json={
            "name": "Apna Omni Dock Gen 2",
            "tagline": "Edge NPU charging hub",
            "launch_status": "prototype",
            "estimated_price": "4999.00",
            "is_own_innovation": True,
        },
    )
    assert launch_res.status_code == 201
    lid = launch_res.json()["id"]

    lab_page = client.get("/innovation-lab")
    assert lab_page.status_code == 200
    assert "Apna Omni Dock Gen 2" in lab_page.text

    notify_res = client.post(
        f"/api/launches/{lid}/notify",
        json={"email": "early@example.com", "name": "Early Adopter"},
    )
    assert notify_res.status_code == 201
    assert db_session.query(LaunchInterest).filter(LaunchInterest.launch_id == lid).count() == 1

    # Newsletter real DB persistence
    news_res = client.post("/api/newsletter/subscribe", json={"email": "news18@example.com"})
    assert news_res.status_code == 201
    assert db_session.query(NewsletterSubscription).filter(NewsletterSubscription.email == "news18@example.com").first() is not None

    # Knowledge Base FAQ CRUD & Public search
    prod = db_session.query(Product).first()
    faq_res = client.post(
        "/api/admin/faqs",
        headers=admin_hdrs,
        json={
            "product_id": prod.id,
            "category_tag": "setup",
            "question": "How to reset Matter pairing?",
            "answer": "Hold reset pin for 6 seconds until blue LED pulses.",
        },
    )
    assert faq_res.status_code == 201
    kb_page = client.get("/support/knowledge-base?q=Matter")
    assert kb_page.status_code == 200
    assert "Hold reset pin for 6 seconds" in kb_page.text


def test_product_registration_warranty_claims_and_idor(
    client: TestClient, db_session: Session, admin_account
):
    admin_hdrs = _admin_headers(client)
    seed_ai_catalog(db_session)

    buyer_a = _create_customer_token(client, name="Buyer A", email="buyera18@example.com", mobile="9881000021")
    buyer_b = _create_customer_token(client, name="Buyer B", email="buyerb18@example.com", mobile="9881000022")
    hdrs_a = {"Authorization": f"Bearer {buyer_a['access_token']}"}
    hdrs_b = {"Authorization": f"Bearer {buyer_b['access_token']}"}

    prod = db_session.query(Product).filter(Product.sku == "AM-AI-HUB-01").first()
    assert prod is not None and prod.warranty_months == 24

    # Delivered order for Buyer A
    delivered_ord = Order(
        order_number="AM-WARR-2001",
        user_id=buyer_a["user"]["id"],
        shipping_full_name="Buyer A",
        shipping_mobile="9881000021",
        shipping_address_line1="Lane 1",
        shipping_city="Pune",
        shipping_state="MH",
        shipping_pincode="411001",
        payment_method="cod",
        payment_status="paid",
        order_status="delivered",
        subtotal_mrp=prod.original_price,
        discount_amount=Decimal("0.00"),
        subtotal=prod.discounted_price,
        shipping_charge=Decimal("39.00"),
        total_amount=prod.discounted_price + Decimal("39.00"),
        delivered_at=datetime.now(timezone.utc),
    )
    db_session.add(delivered_ord)
    db_session.flush()
    deliv_item = OrderItem(
        order_id=delivered_ord.id,
        product_id=prod.id,
        product_name=prod.name,
        product_sku=prod.sku,
        original_unit_price=prod.original_price,
        unit_price=prod.discounted_price,
        quantity=1,
        line_total=prod.discounted_price,
        return_policy_snapshot="returnable",
        item_status="delivered",
    )
    db_session.add(deliv_item)

    # Pending (non-delivered) order for Buyer A
    pending_ord = Order(
        order_number="AM-WARR-2002",
        user_id=buyer_a["user"]["id"],
        shipping_full_name="Buyer A",
        shipping_mobile="9881000021",
        shipping_address_line1="Lane 1",
        shipping_city="Pune",
        shipping_state="MH",
        shipping_pincode="411001",
        payment_method="cod",
        payment_status="cod_pending",
        order_status="pending",
        subtotal_mrp=prod.original_price,
        discount_amount=Decimal("0.00"),
        subtotal=prod.discounted_price,
        shipping_charge=Decimal("39.00"),
        total_amount=prod.discounted_price + Decimal("39.00"),
    )
    db_session.add(pending_ord)
    db_session.flush()
    pend_item = OrderItem(
        order_id=pending_ord.id,
        product_id=prod.id,
        product_name=prod.name,
        product_sku=prod.sku,
        original_unit_price=prod.original_price,
        unit_price=prod.discounted_price,
        quantity=1,
        line_total=prod.discounted_price,
        return_policy_snapshot="returnable",
        item_status="pending",
    )
    db_session.add(pend_item)
    db_session.commit()

    # Non-delivered order blocked from registration
    bad_reg = client.post(
        "/api/warranty/registrations",
        headers=hdrs_a,
        json={"order_id": pending_ord.id, "order_item_id": pend_item.id, "serial_number": "SN-PENDING-01"},
    )
    assert bad_reg.status_code == 400

    # Buyer B IDOR blocked from registering Buyer A's item
    idor_reg = client.post(
        "/api/warranty/registrations",
        headers=hdrs_b,
        json={"order_id": delivered_ord.id, "order_item_id": deliv_item.id, "serial_number": "SN-IDOR-001"},
    )
    assert idor_reg.status_code in (403, 404)

    # Buyer A registers delivered item cleanly -> masked serial + duplicate blocked
    reg_ok = client.post(
        "/api/warranty/registrations",
        headers=hdrs_a,
        json={"order_id": delivered_ord.id, "order_item_id": deliv_item.id, "serial_number": "AMHUB-99887766"},
    )
    assert reg_ok.status_code == 201
    reg_data = reg_ok.json()
    assert reg_data["masked_serial"].endswith("7766")
    assert "99887766" not in reg_data["masked_serial"]
    assert reg_data["is_warranty_active"] is True

    dup_reg = client.post(
        "/api/warranty/registrations",
        headers=hdrs_a,
        json={"order_id": delivered_ord.id, "order_item_id": deliv_item.id, "serial_number": "AMHUB-99887766"},
    )
    assert dup_reg.status_code == 409

    # Buyer B cannot submit warranty claim against Buyer A's registration
    idor_claim = client.post(
        "/api/warranty/claims",
        headers=hdrs_b,
        json={
            "registration_id": reg_data["id"],
            "issue_title": "Not my device",
            "issue_description": "Attempting unauthorized claim access.",
        },
    )
    assert idor_claim.status_code in (403, 404)

    # Buyer A submits Warranty Claim -> Admin verifies registration & approves claim
    claim_ok = client.post(
        "/api/warranty/claims",
        headers=hdrs_a,
        json={
            "registration_id": reg_data["id"],
            "issue_title": "Microphone static on wakeup",
            "issue_description": "Far-field array shows intermittent crackle when wake word triggers.",
        },
    )
    assert claim_ok.status_code == 201
    claim_id = claim_ok.json()["id"]

    assert (
        client.patch(
            f"/api/admin/warranties/registrations/{reg_data['id']}",
            headers=admin_hdrs,
            json={"verification_status": "verified", "admin_note": "Serial matched factory batch"},
        ).status_code
        == 200
    )
    upd_claim = client.patch(
        f"/api/admin/warranties/claims/{claim_id}",
        headers=admin_hdrs,
        json={"status": "approved", "admin_notes": "Replacement unit scheduled"},
    )
    assert upd_claim.status_code == 200
    assert upd_claim.json()["status"] == "approved"


def test_ai_recommendation_chatbot_privacy_fallback_llm_and_limits(
    client: TestClient, db_session: Session, monkeypatch, admin_account
):
    admin_hdrs = _admin_headers(client)
    seed_ai_catalog(db_session)

    # 1. Recommendation respects budget under ₹5000 & real catalog only
    rec = client.post(
        "/api/ai/recommend",
        json={"query": "Suggest an AI gadget for students under ₹5000", "max_budget": 5000},
    )
    assert rec.status_code == 200
    rec_json = rec.json()
    assert len(rec_json["recommendations"]) >= 1
    for item in rec_json["recommendations"]:
        clean_price = str(item["price"]).replace("₹", "").replace(",", "").strip()
        assert Decimal(clean_price) <= Decimal("5000.00")

    # 2. Chatbot protects private order lookup for guests & cross-user
    buyer = _create_customer_token(client, name="Chat Buyer", email="chat18@example.com", mobile="9881000025")
    other = _create_customer_token(client, name="Other User", email="other18@example.com", mobile="9881000026")
    order = Order(
        order_number="AM-CHAT-9001",
        user_id=buyer["user"]["id"],
        shipping_full_name="Chat Buyer",
        shipping_mobile="9881000025",
        shipping_address_line1="Tech Ave",
        shipping_city="Pune",
        shipping_state="MH",
        shipping_pincode="411001",
        payment_method="cod",
        payment_status="cod_pending",
        order_status="shipped",
        subtotal_mrp=Decimal("3999.00"),
        discount_amount=Decimal("0.00"),
        subtotal=Decimal("3999.00"),
        shipping_charge=Decimal("39.00"),
        total_amount=Decimal("4038.00"),
    )
    db_session.add(order)
    db_session.commit()

    guest_priv = client.post("/api/ai/chat", json={"message": "Track order #AM-CHAT-9001"})
    assert guest_priv.status_code == 200
    assert "AM-CHAT-9001" not in guest_priv.json()["reply"] or "sign in" in guest_priv.json()["reply"].lower()

    other_hdrs = {"Authorization": f"Bearer {other['access_token']}"}
    other_priv = client.post(
        "/api/ai/chat", headers=other_hdrs, json={"message": "Status of AM-CHAT-9001"}
    )
    assert other_priv.status_code == 200
    assert "shipped" not in other_priv.json()["reply"].lower()

    buyer_hdrs = {"Authorization": f"Bearer {buyer['access_token']}"}
    owner_priv = client.post(
        "/api/ai/chat", headers=buyer_hdrs, json={"message": "Status of AM-CHAT-9001"}
    )
    assert owner_priv.status_code == 200
    assert "shipped" in owner_priv.json()["reply"].lower()

    # 3. Mocked external LLM path succeeds & fallback works on LLM exception
    monkeypatch.setattr(ai_service_module, "_call_configured_llm", lambda *_a, **_kw: "Grounded LLM pick: Voice Core Pro fits under 5000.")
    monkeypatch.setattr(type(ai_service_module.settings), "is_ai_configured", property(lambda _s: True))
    llm_rec = client.post("/api/ai/recommend", json={"query": "voice hub under 5000"})
    assert llm_rec.status_code == 200
    assert llm_rec.json()["used_llm"] is True

    # Simulate LLM exception -> seamless deterministic fallback
    def _boom(*_a, **_kw):
        raise RuntimeError("Upstream timeout")

    monkeypatch.setattr(ai_service_module, "_call_configured_llm", _boom)
    fb_rec = client.post("/api/ai/recommend", json={"query": "voice hub under 5000"})
    assert fb_rec.status_code == 200
    assert fb_rec.json()["used_llm"] is False
    assert len(fb_rec.json()["recommendations"]) >= 1

    # 4. Daily usage limit enforced from Admin StoreSetting
    assert (
        client.put(
            "/api/admin/settings",
            headers=admin_hdrs,
            json={"ai_daily_limit_per_user": 2},
        ).status_code
        == 200
    )
    # buyer already made 1 request above; 1 more succeeds, next triggers 429
    ok2 = client.post("/api/ai/recommend", headers=buyer_hdrs, json={"query": "smart ring"})
    assert ok2.status_code == 200
    blocked3 = client.post("/api/ai/recommend", headers=buyer_hdrs, json={"query": "smart earbuds"})
    assert blocked3.status_code == 429


def test_reports_breakdown_sales_reset_seo_and_alembic_e9a7c3f1b520(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch, admin_account
):
    admin_hdrs = _admin_headers(client)
    seed_ai_catalog(db_session)

    # Create order with Own Brand product + verify Own vs Partner revenue analytics & Sales Reset FK safety
    cust = _create_customer_token(client, name="Report Buyer", email="rep18@example.com", mobile="9881000028")
    own_prod = db_session.query(Product).filter(Product.sku == "AM-AI-HUB-01").first()
    ord1 = Order(
        order_number="AM-RPT-5001",
        user_id=cust["user"]["id"],
        shipping_full_name="Report Buyer",
        shipping_mobile="9881000028",
        shipping_address_line1="Tech Lane",
        shipping_city="Pune",
        shipping_state="MH",
        shipping_pincode="411001",
        payment_method="cod",
        payment_status="paid",
        order_status="delivered",
        subtotal_mrp=own_prod.original_price,
        discount_amount=Decimal("0.00"),
        subtotal=own_prod.discounted_price,
        shipping_charge=Decimal("39.00"),
        total_amount=own_prod.discounted_price + Decimal("39.00"),
        delivered_at=datetime.now(timezone.utc),
    )
    db_session.add(ord1)
    db_session.flush()
    oi = OrderItem(
        order_id=ord1.id,
        product_id=own_prod.id,
        product_name=own_prod.name,
        product_sku=own_prod.sku,
        original_unit_price=own_prod.original_price,
        unit_price=own_prod.discounted_price,
        quantity=1,
        line_total=own_prod.discounted_price,
        return_policy_snapshot="returnable",
        item_status="delivered",
    )
    db_session.add(oi)
    db_session.commit()

    # Register warranty on order item to verify sales reset safely clears dependent warranty records
    client.post(
        "/api/warranty/registrations",
        headers={"Authorization": f"Bearer {cust['access_token']}"},
        json={"order_id": ord1.id, "order_item_id": oi.id, "serial_number": "RESET-TEST-1122"},
    )

    rpt = client.get("/api/admin/reports/summary?product_origin=own_brand", headers=admin_hdrs)
    assert rpt.status_code == 200
    assert Decimal(rpt.json()["own_brand_revenue"]) == own_prod.discounted_price

    # Seed AI Categories endpoint works cleanly
    assert client.post("/api/admin/categories/seed-ai", headers=admin_hdrs).status_code == 200

    # SEO routes
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert "application/xml" in sitemap.headers["content-type"]
    assert "/our-brand" in sitemap.text
    assert "/innovation-lab" in sitemap.text

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Disallow: /admin/" in robots.text

    # Sales Reset clears orders & dependent warranty claims/registrations while preserving brands & products
    reset_res = client.post(
        "/api/admin/settings/reset-sales",
        headers=admin_hdrs,
        json={"confirmation_phrase": "RESET SALES"},
    )
    assert reset_res.status_code == 200
    assert db_session.query(Order).count() == 0
    assert db_session.query(ProductRegistration).count() == 0
    assert db_session.query(Brand).filter(Brand.is_deleted.is_(False)).count() >= 4
    assert db_session.query(Product).filter(Product.is_deleted.is_(False)).count() >= 5

    # Alembic non-destructive upgrade/downgrade verification for e9a7c3f1b520
    mig_db = tmp_path / "mig_ai_test.db"
    mig_url = f"sqlite:///{mig_db.as_posix()}"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", mig_url)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", mig_url)
    command.upgrade(cfg, "d8f4a2e6b310")

    engine = create_engine(f"sqlite:///{mig_db.as_posix()}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO categories (name, slug, display_order, is_active, is_deleted) "
                "VALUES ('AI Gadgets', 'ai-gadgets', 1, 1, 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO products (category_id, name, slug, sku, original_price, discounted_price, stock_quantity, low_stock_threshold, is_active, is_featured, is_deleted, return_policy) "
                "VALUES (1, 'Legacy AI Sensor', 'legacy-ai-sensor', 'LEG-AI-1', 1500.00, 1299.00, 8, 2, 1, 0, 0, 'non_returnable')"
            )
        )

    command.upgrade(cfg, "e9a7c3f1b520")
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT name, product_origin, warranty_months FROM products WHERE sku='LEG-AI-1'")
        ).fetchone()
        assert row is not None and row[0] == "Legacy AI Sensor" and row[1] == "third_party" and row[2] == 12
        brands_tbl = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='brands'")
        ).fetchone()
        assert brands_tbl is not None

    command.downgrade(cfg, "d8f4a2e6b310")
    with engine.connect() as conn:
        legacy_row = conn.execute(
            text("SELECT name FROM products WHERE sku='LEG-AI-1'")
        ).fetchone()
        assert legacy_row is not None and legacy_row[0] == "Legacy AI Sensor"


def test_nexora_brand_logo_across_portals(
    client: TestClient, db_session: Session, admin_account
):
    """Verify NEXORA rounded-square SVG logo replaces old AM/apna Market headers cleanly across all portals."""
    assert client.get("/static/customer/images/nexora-mark.svg").status_code == 200

    # Customer login header (dark navbar)
    cust_login_html = client.get("/login").text
    assert 'class="brand-name">NEXORA<' in cust_login_html
    assert 'href="/static/customer/images/nexora-mark.svg"' in cust_login_html
    assert ">apna <" not in cust_login_html
    assert ">AM<" not in cust_login_html

    # Admin login (light card) and Admin console sidebar
    admin_login_html = client.get("/admin/login").text
    assert "NEXORA" in admin_login_html
    assert ">AM<" not in admin_login_html
    assert "Apna Market Admin" not in admin_login_html

    admin_res = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert admin_res.status_code == 200
    admin_dash_html = client.get("/admin/dashboard").text
    assert '<strong class="nexora-brand-title-dark">NEXORA</strong>' in admin_dash_html
    assert ">AM<" not in admin_dash_html

    # Shopkeeper login, registration, and dashboard sidebar
    for route in ("/shopkeeper/login", "/shopkeeper/register"):
        sk_html = client.get(route).text
        assert "NEXORA" in sk_html
        assert ">AM<" not in sk_html

