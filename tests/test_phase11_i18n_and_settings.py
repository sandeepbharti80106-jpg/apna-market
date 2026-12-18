"""Phase 11 tests for Multi-Language (EN/HI/MR), Editable Minimum Order Amount, and Razorpay Toggle."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.banner import Banner
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.store_setting import StoreSetting
from app.models.user import Address, User


def _login_admin(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_customer_and_catalog(client: TestClient, db: Session) -> dict:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Rohan Kulkarni",
            "email": "rohan@example.com",
            "mobile_number": "9888811122",
            "password": "RohanPassword1",
            "confirm_password": "RohanPassword1",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/auth/login",
        json={"email": "rohan@example.com", "password": "RohanPassword1"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    user = db.query(User).filter(User.email == "rohan@example.com").first()
    addr = Address(
        user_id=user.id,
        full_name="Rohan Kulkarni",
        mobile_number="9888811122",
        address_line1="104 FC Road",
        city="Pune",
        state="Maharashtra",
        pincode="411004",
        is_default=True,
    )
    cat = Category(name="Grocery", slug="grocery-p11", display_order=1, is_active=True)
    db.add_all([addr, cat])
    db.flush()

    p50 = Product(
        category_id=cat.id,
        name="Organico Jaggery 500g",
        slug="organico-jaggery-500g",
        sku="P11-50",
        short_description="Pure chemical-free sugarcane jaggery",
        description="Handcrafted natural golden jaggery block.",
        original_price=Decimal("70.00"),
        discounted_price=Decimal("50.00"),
        stock_quantity=40,
        is_active=True,
    )
    p1 = Product(
        category_id=cat.id,
        name="Unit Rupeepack",
        slug="unit-rupeepack",
        sku="P11-01",
        original_price=Decimal("2.00"),
        discounted_price=Decimal("1.00"),
        stock_quantity=1000,
        is_active=True,
    )
    db.add_all([p50, p1])
    db.commit()
    db.refresh(addr)
    db.refresh(p50)
    db.refresh(p1)

    return {
        "headers": headers,
        "user": user,
        "address_id": addr.id,
        "category_id": cat.id,
        "p50": p50,
        "p1": p1,
    }


def _fill_cart_qty(client: TestClient, headers: dict, product_id: int, total_qty: int) -> None:
    client.delete("/api/cart", headers=headers)
    remaining = total_qty
    while remaining > 0:
        qty = min(remaining, 50)
        res = client.post(
            "/api/cart/items",
            json={"product_id": product_id, "quantity": qty},
            headers=headers,
        )
        assert res.status_code == 201
        remaining -= qty


def test_multilanguage_selector_switching_persistence_and_untranslated_entities(
    client: TestClient, db_session: Session
) -> None:
    """Verify EN/HI/MR language switching, cookie persistence, and entity-name preservation."""
    setup = _setup_customer_and_catalog(client, db_session)
    headers = setup["headers"]
    p50 = setup["p50"]

    # Place one sample order (2 x ₹50 = ₹100) so /my-orders exercises order number & status translations
    _fill_cart_qty(client, headers, p50.id, 2)
    ord_res = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "cod"},
        headers=headers,
    )
    assert ord_res.status_code == 201
    order_number = ord_res.json()["order_number"]

    # Default language is EN, selector renders immediately LEFT of Wishlist link
    home_en = client.get("/")
    assert home_en.status_code == 200
    html_en = home_en.text
    assert '<html lang="en">' in html_en
    assert 'id="lang-select"' in html_en
    assert "English</option>" in html_en
    assert "हिंदी</option>" in html_en
    assert "मराठी</option>" in html_en
    assert html_en.index('id="lang-select"') < html_en.index('href="/wishlist"')
    assert "Shop by Category" in html_en
    assert 'data-i18n="home.shop_by_category"' in html_en

    # CSS and translations.js contain selector styles, i18n data, and mobile responsive rules
    css_res = client.get("/static/customer/css/storefront.css")
    assert css_res.status_code == 200
    assert ".lang-select" in css_res.text
    assert "@media (max-width: 767px)" in css_res.text

    trans_res = client.get("/static/customer/js/translations.js")
    assert trans_res.status_code == 200
    assert "applyTranslations" in trans_res.text
    assert "apna_market_lang" in trans_res.text

    from app.utils.i18n import TRANSLATIONS

    assert set(TRANSLATIONS["en"].keys()) == set(TRANSLATIONS["hi"].keys()) == set(TRANSLATIONS["mr"].keys())

    # Invalid language rejected
    bad_lang = client.post("/api/language", json={"language": "fr"})
    assert bad_lang.status_code == 400

    # Switch to Hindi and verify cookie persistence across pages
    set_hi = client.post("/api/language", json={"language": "hi"})
    assert set_hi.status_code == 200
    assert set_hi.json()["language"] == "hi"
    assert set_hi.cookies.get("am_lang") == "hi"

    home_hi = client.get("/").text
    assert '<html lang="hi">' in home_hi
    assert "श्रेणी के अनुसार खरीदें" in home_hi
    assert "Apna Market" in home_hi  # Brand preserved

    # Product name & description NOT translated; UI labels & statuses ARE translated
    detail_hi = client.get(f"/products/{p50.id}").text
    assert p50.name in detail_hi
    assert p50.description in detail_hi
    assert "कार्ट में जोड़ें" in detail_hi

    orders_hi = client.get("/my-orders").text
    assert order_number in orders_hi
    assert "Rohan Kulkarni" in orders_hi
    assert "मेरे ऑर्डर का इतिहास" in orders_hi
    assert "कन्फर्म" in orders_hi

    # API validation/error messages localize in Hindi while preserving English default
    _fill_cart_qty(client, headers, p50.id, 1)  # ₹50 < ₹100 minimum
    cart_hi = client.get("/api/cart", headers=headers).json()
    assert "न्यूनतम ऑर्डर राशि ₹100 है।" == cart_hi["minimum_order_message"]

    # Switch to Marathi and verify persistence across checkout, cart, profile, wishlist, auth
    set_mr = client.post("/api/language", json={"language": "mr"})
    assert set_mr.status_code == 200
    assert set_mr.cookies.get("am_lang") == "mr"

    cart_mr_html = client.get("/cart").text
    assert '<html lang="mr">' in cart_mr_html
    assert "शॉपिंग कार्ट" in cart_mr_html
    assert "किमान ऑर्डर रक्कम ₹100 आहे." in cart_mr_html

    checkout_mr_html = client.get("/checkout").text
    assert "सुरक्षित चेकआउट" in checkout_mr_html

    profile_mr_html = client.get("/profile").text
    assert "माझी प्रोफाइल आणि पत्ते" in profile_mr_html
    assert "Rohan Kulkarni" in profile_mr_html

    wish_mr_html = client.get("/wishlist").text
    assert "माझी विशलिस्ट" in wish_mr_html

    orders_mr_html = client.get("/my-orders").text
    assert "माझ्या ऑर्डर्सचा इतिहास" in orders_mr_html
    assert order_number in orders_mr_html

    # Seeded catalog product/category names translate cleanly while unknown products keep original text
    seeded_prod = Product(
        category_id=setup["category_id"],
        name="India Gate Basmati Rice 1kg",
        slug="india-gate-basmati-rice-1kg-test",
        sku="SEED-RICE-1",
        short_description="Authentic India Gate Basmati Rice 1kg from Apna Market.",
        description="Quality checked India Gate Basmati Rice 1kg in Grocery. Fast doorstep delivery.",
        original_price=Decimal("150.00"),
        discounted_price=Decimal("118.00"),
        stock_quantity=10,
        is_active=True,
    )
    db_session.add(seeded_prod)
    db_session.commit()

    seeded_mr_html = client.get(f"/products/{seeded_prod.id}").text
    assert "इंडिया गेट बासमती तांदूळ 1kg" in seeded_mr_html
    assert "किराणा" in seeded_mr_html
    assert "मुख्यपृष्ठ" in seeded_mr_html

    # API X-Language header works without reloading page
    err_mr = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "cod"},
        headers={**headers, "X-Language": "hi"},
    )
    assert err_mr.status_code == 400
    assert "न्यूनतम ऑर्डर राशि ₹100 है।" == err_mr.json()["detail"]

    # Auth pages localize cleanly too
    client.post("/api/auth/logout")
    for path, marker in (
        ("/login", "पुन्हा स्वागत आहे"),
        ("/register", "ग्राहक खाते तयार करा"),
        ("/verify-email", "तुमचा ईमेल सत्यापित करा"),
        ("/forgot-password", "पासवर्ड विसरलात / रीसेट करा"),
    ):
        res = client.get(path)
        assert res.status_code == 200
        assert marker in res.text

    # Switch back to English
    client.post("/api/language", json={"language": "en"})
    assert '<html lang="en">' in client.get("/").text


def test_admin_editable_minimum_order_amount_and_shipping_tiers(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Admin updates minimum order amount; enforcement & remaining calculation update dynamically while shipping tiers stay intact."""
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_unit_key_123")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_unit_secret_456")

    created_amounts: list[int] = []

    def fake_rzp_create(*, amount_paise: int, receipt: str, notes=None):
        created_amounts.append(amount_paise)
        return {"id": f"order_rzp_{len(created_amounts)}", "amount": amount_paise, "currency": "INR"}

    monkeypatch.setattr("app.services.order_service.create_razorpay_gateway_order", fake_rzp_create)

    setup = _setup_customer_and_catalog(client, db_session)
    cust_headers = setup["headers"]
    p50 = setup["p50"]
    p1 = setup["p1"]

    admin_headers = _login_admin(client)

    # Customer cannot access Admin Settings
    cust_forbidden = client.get("/api/admin/settings", headers=cust_headers)
    assert cust_forbidden.status_code == 403

    # Admin updates Minimum Order Amount to ₹200
    upd = client.put(
        "/api/admin/settings",
        json={"minimum_order_amount": "200.00"},
        headers=admin_headers,
    )
    assert upd.status_code == 200
    assert Decimal(upd.json()["minimum_order_amount"]) == Decimal("200.00")

    # Verify DB persistence directly and Admin Settings UI reflects ₹200
    persisted = db_session.query(StoreSetting).filter(StoreSetting.id == 1).first()
    assert persisted is not None
    assert Decimal(persisted.minimum_order_amount) == Decimal("200.00")

    settings_page = client.get("/admin/settings")
    assert settings_page.status_code == 200
    assert "Order Settings" in settings_page.text
    assert "Payment Settings" in settings_page.text
    assert "200.00" in settings_page.text

    # Cart with ₹50 (< ₹200): remaining ₹150 shown in Cart & Checkout
    _fill_cart_qty(client, cust_headers, p50.id, 1)
    cart_50 = client.get("/api/cart", headers=cust_headers).json()
    assert Decimal(cart_50["minimum_order_amount"]) == Decimal("200.00")
    assert Decimal(cart_50["remaining_for_minimum_order"]) == Decimal("150.00")
    assert cart_50["meets_minimum_order"] is False
    assert cart_50["minimum_order_message"] == "Minimum order amount is ₹200."

    cart_html = client.get("/cart").text
    assert "Minimum order amount is ₹200." in cart_html
    assert "Add ₹150 more to confirm your order." in cart_html

    checkout_html = client.get("/checkout").text
    assert "Minimum order amount is ₹200." in checkout_html
    assert "Add ₹150 more to confirm your order." in checkout_html

    # Orders at ₹199 (below ₹200) must be rejected for COD, Buy Now, and Razorpay
    _fill_cart_qty(client, cust_headers, p1.id, 199)
    cod_199 = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "cod"},
        headers=cust_headers,
    )
    assert cod_199.status_code == 400
    assert "₹200" in cod_199.json()["detail"]

    rzp_199 = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": setup["address_id"]},
        headers=cust_headers,
    )
    assert rzp_199.status_code == 400
    assert "₹200" in rzp_199.json()["detail"]

    buy_now_50 = client.post(
        "/api/orders/checkout",
        json={
            "address_id": setup["address_id"],
            "payment_method": "cod",
            "buy_now_product_id": p50.id,
            "buy_now_quantity": 1,
        },
        headers=cust_headers,
    )
    assert buy_now_50.status_code == 400
    assert "₹200" in buy_now_50.json()["detail"]

    # Boundary ₹200 succeeds and uses ₹151-₹250 shipping tier (₹19 => final ₹219)
    _fill_cart_qty(client, cust_headers, p1.id, 200)
    cart_200 = client.get("/api/cart", headers=cust_headers).json()
    assert cart_200["meets_minimum_order"] is True
    assert Decimal(cart_200["shipping_charge"]) == Decimal("19.00")
    assert Decimal(cart_200["final_amount"]) == Decimal("219.00")

    cod_200 = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "cod"},
        headers=cust_headers,
    )
    assert cod_200.status_code == 201
    assert Decimal(cod_200.json()["shipping_charge"]) == Decimal("19.00")
    assert Decimal(cod_200.json()["total_amount"]) == Decimal("219.00")

    # Above ₹250 and above ₹350 keep exact ₹29 and ₹39 shipping tiers with Razorpay
    _fill_cart_qty(client, cust_headers, p1.id, 251)
    rzp_251 = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": setup["address_id"]},
        headers=cust_headers,
    )
    assert rzp_251.status_code == 201
    assert rzp_251.json()["amount_paise"] == 28000  # 251 + 29 = ₹280


def test_admin_online_payment_toggle_ui_api_security_and_credentials(
    client: TestClient, db_session: Session, admin_account, monkeypatch
) -> None:
    """Verify Razorpay toggle hides Razorpay & forces COD in UI, blocks API with 403, and tolerates missing creds."""
    secret_sentinel = "rzp_live_super_secret_should_never_leak"
    # 1. Enabled + missing credentials -> warning shown in Admin Console without crashing app
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")

    admin_headers = _login_admin(client)
    get_res = client.get("/api/admin/settings", headers=admin_headers)
    assert get_res.status_code == 200
    assert get_res.json()["online_payment_enabled"] is True
    assert get_res.json()["razorpay_configured"] is False
    assert get_res.json()["razorpay_warning"]

    admin_html = client.get("/admin/settings").text
    assert "ENABLED" in admin_html
    assert "RAZORPAY_KEY_ID or RAZORPAY_KEY_SECRET is not configured" in admin_html

    # 2. Setup customer with eligible cart (3 x ₹50 = ₹150 >= ₹100)
    setup = _setup_customer_and_catalog(client, db_session)
    cust_headers = setup["headers"]
    p50 = setup["p50"]
    _fill_cart_qty(client, cust_headers, p50.id, 3)

    # While enabled: Checkout shows BOTH Razorpay and Cash on Delivery
    chk_enabled = client.get("/checkout").text
    assert 'id="payment-opt-razorpay"' in chk_enabled
    assert 'id="payment-opt-cod"' in chk_enabled
    assert 'id="online-payment-disabled-banner"' not in chk_enabled

    # 3. Admin disables Online Payment (while Razorpay creds are missing — must succeed cleanly)
    disable_res = client.put(
        "/api/admin/settings",
        json={"online_payment_enabled": False},
        headers=admin_headers,
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["online_payment_enabled"] is False
    assert disable_res.json()["razorpay_warning"] is None

    admin_html_disabled = client.get("/admin/settings").text
    assert "DISABLED" in admin_html_disabled

    # Even if Razorpay credentials ARE configured later, backend STILL enforces HTTP 403 while disabled
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_present_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", secret_sentinel)

    # Persists in PostgreSQL across sessions
    db_session.expire_all()
    persisted = db_session.query(StoreSetting).filter(StoreSetting.id == 1).first()
    assert persisted.online_payment_enabled is False

    # Checkout while disabled: hides Razorpay, shows COD only (auto-checked) + warning message
    chk_disabled = client.get("/checkout").text
    assert 'id="payment-opt-razorpay"' not in chk_disabled
    assert 'id="payment-opt-cod"' in chk_disabled
    assert 'value="cod" checked' in chk_disabled
    assert "Online payment is temporarily unavailable. Please choose Cash on Delivery." in chk_disabled
    assert secret_sentinel not in chk_disabled

    # Localized warning shown in Hindi & Marathi on Checkout
    client.post("/api/language", json={"language": "hi"})
    assert "ऑनलाइन भुगतान अस्थायी रूप से अनुपलब्ध है। कृपया कैश ऑन डिलीवरी चुनें।" in client.get("/checkout").text
    client.post("/api/language", json={"language": "mr"})
    assert "ऑनलाइन पेमेंट तात्पुरते उपलब्ध नाही. कृपया कॅश ऑन डिलिव्हरी निवडा." in client.get("/checkout").text
    client.post("/api/language", json={"language": "en"})

    # Direct API call to create Razorpay order MUST fail with HTTP 403
    rzp_blocked = client.post(
        "/api/payments/razorpay/create-order",
        json={"address_id": setup["address_id"]},
        headers=cust_headers,
    )
    assert rzp_blocked.status_code == 403
    assert "Cash on Delivery" in rzp_blocked.json()["detail"]

    # Attempting to sneak payment_method='razorpay' via /api/orders/checkout also fails with 403
    sneak_blocked = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "razorpay"},
        headers=cust_headers,
    )
    assert sneak_blocked.status_code == 403

    # COD continues working normally while online payment is disabled
    cod_ok = client.post(
        "/api/orders/checkout",
        json={"address_id": setup["address_id"], "payment_method": "cod"},
        headers=cust_headers,
    )
    assert cod_ok.status_code == 201
    assert cod_ok.json()["payment_method"] == "cod"
    assert Decimal(cod_ok.json()["shipping_charge"]) == Decimal("9.00")
    assert Decimal(cod_ok.json()["total_amount"]) == Decimal("159.00")

    # Never expose Razorpay API secret on Admin UI either
    assert secret_sentinel not in client.get("/admin/settings").text


def test_hero_banner_trilingual_and_mobile_navbar_layout(
    client: TestClient, db_session: Session
) -> None:
    """Verify Chitegaon hero banner translates across EN/HI/MR and mobile navbar keeps single-row CSS & markup."""
    setup = _setup_customer_and_catalog(client, db_session)

    # 1. Logged-in customer navbar structure & mobile CSS rules
    home_en = client.get("/")
    assert home_en.status_code == 200
    html_en = home_en.text
    assert 'class="profile-username"' in html_en
    assert 'class="profile-caret"' in html_en
    assert "Your Chitegaon Market Is Now Online" in html_en
    assert "Order from Home" in html_en
    assert "Explore Offers →" in html_en
    assert 'data-i18n="home.banner_title"' in html_en
    assert 'data-i18n="home.banner_subtitle"' in html_en
    assert 'data-i18n="home.shop_by_category_cta"' in html_en

    css_text = client.get("/static/customer/css/storefront.css").text
    assert "@media (max-width: 640px)" in css_text
    assert "flex-wrap: nowrap;" in css_text
    assert ".profile-username" in css_text

    # Hero SVG background contains no hardcoded English text collision
    svg_text = client.get("/static/customer/images/banner-placeholder.svg").text
    assert "<text" not in svg_text

    # Fallback hero translates across Hindi and Marathi
    client.post("/api/language", json={"language": "hi"})
    home_hi = client.get("/").text
    assert "आपका चितेगांव मार्केट अब ऑनलाइन" in home_hi
    assert "घर बैठे ऑर्डर करें" in home_hi
    assert "ऑफर देखें →" in home_hi

    client.post("/api/language", json={"language": "mr"})
    home_mr = client.get("/").text
    assert "तुमचा चितेगाव मार्केट आता ऑनलाइन" in home_mr
    assert "घरबसल्या ऑर्डर करा" in home_mr
    assert "ऑफर्स पहा →" in home_mr

    # 2. DB Banner record using Chitegaon hero text also translates across all 3 languages
    db_banner = Banner(
        title="Your Chitegaon Market Is Now Online",
        subtitle="Order from Home",
        badge_text="WELCOME TO APNA MARKET",
        image_url="/static/customer/images/banner-placeholder.svg",
        link_url="/products",
        display_order=1,
        is_active=True,
    )
    db_session.add(db_banner)
    db_session.commit()

    client.post("/api/language", json={"language": "en"})
    banner_en = client.get("/").text
    assert "Your Chitegaon Market Is Now Online" in banner_en
    assert "Order from Home" in banner_en
    assert "Explore Offers →" in banner_en

    client.post("/api/language", json={"language": "hi"})
    banner_hi = client.get("/").text
    assert "आपका चितेगांव मार्केट अब ऑनलाइन" in banner_hi
    assert "घर बैठे ऑर्डर करें" in banner_hi
    assert "ऑफर देखें →" in banner_hi

    client.post("/api/language", json={"language": "mr"})
    banner_mr = client.get("/").text
    assert "तुमचा चितेगाव मार्केट आता ऑनलाइन" in banner_mr
    assert "घरबसल्या ऑर्डर करा" in banner_mr
    assert "ऑफर्स पहा →" in banner_mr

    client.post("/api/language", json={"language": "en"})
