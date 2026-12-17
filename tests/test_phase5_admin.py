"""Phase 5 tests for Admin dashboard pages, RBAC protection, CRUD, and Pillow uploads."""

from io import BytesIO
from pathlib import Path

import cloudinary.uploader
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.config import settings
from app.models.banner import Banner
from app.models.category import Category
from app.models.product import ProductImage


def _make_png_bytes() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (120, 120), color=(30, 58, 138))
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_admin_pages_block_guests_and_customers(
    client: TestClient, admin_account
) -> None:
    """Guests redirect to /admin/login; logged-in customers receive 403 on /admin/*."""
    guest_dash = client.get("/admin/dashboard", follow_redirects=False)
    assert guest_dash.status_code == 302
    assert guest_dash.headers["location"] == "/admin/login"

    # Register & login customer via cookies
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Buyer One",
            "email": "buyer@example.com",
            "mobile_number": "9123456780",
            "password": "BuyerPassword1",
            "confirm_password": "BuyerPassword1",
        },
    )
    client.post(
        "/api/auth/login",
        json={"email": "buyer@example.com", "password": "BuyerPassword1"},
    )

    cust_admin_page = client.get("/admin/dashboard", follow_redirects=False)
    assert cust_admin_page.status_code == 403

    cust_admin_api = client.get("/api/admin/dashboard")
    assert cust_admin_api.status_code == 403


def test_admin_crud_categories_products_banners_and_image_validation(
    client: TestClient, admin_account, tmp_path: Path, monkeypatch
) -> None:
    """Verify full admin CRUD, Pillow image upload validation, and admin HTML rendering."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Create Category
    cat_res = client.post(
        "/api/admin/categories",
        json={"name": "Grocery", "description": "Daily essentials", "display_order": 1},
        headers=headers,
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    # Create Product
    prod_res = client.post(
        "/api/admin/products",
        json={
            "category_id": cat_id,
            "name": "Organic Toor Dal 1kg",
            "original_price": "180.00",
            "discounted_price": "144.00",
            "stock_quantity": 20,
            "is_featured": True,
        },
        headers=headers,
    )
    assert prod_res.status_code == 201
    prod_id = prod_res.json()["id"]
    assert prod_res.json()["discount_percentage"] == 20

    # Reject non-image spoofed upload
    bad_upload = client.post(
        f"/api/admin/products/{prod_id}/images",
        files={"file": ("evil.png", b"not-a-real-image", "image/png")},
        headers=headers,
    )
    assert bad_upload.status_code == 400

    # Accept valid PNG upload processed by Pillow
    good_upload = client.post(
        f"/api/admin/products/{prod_id}/images?is_primary=true",
        files={"file": ("dal.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert good_upload.status_code == 201
    assert good_upload.json()["image_url"].startswith("/uploads/products/")

    # Adjust Stock
    stock_res = client.post(
        f"/api/admin/products/{prod_id}/stock",
        json={"quantity_delta": 5, "note": "Restock batch"},
        headers=headers,
    )
    assert stock_res.status_code == 200
    assert stock_res.json()["new_stock"] == 25

    # Upload & Create Banner
    banner_img = client.post(
        "/api/admin/banners/upload-image",
        files={"file": ("banner.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert banner_img.status_code == 200
    banner_res = client.post(
        "/api/admin/banners",
        json={
            "title": "Fresh Harvest Week",
            "badge_text": "SAVE 20%",
            "image_url": banner_img.json()["image_url"],
            "is_active": True,
        },
        headers=headers,
    )
    assert banner_res.status_code == 201

    # Verify all Admin HTML pages render cleanly
    for path in (
        "/admin/dashboard",
        "/admin/products",
        "/admin/products/add",
        f"/admin/products/{prod_id}/edit",
        "/admin/categories",
        "/admin/orders",
        "/admin/customers",
        "/admin/banners",
        "/admin/reports",
    ):
        page = client.get(path)
        assert page.status_code == 200, f"Failed rendering {path}"

    # Verify Edit button appears after Delete on /admin/banners and /admin/categories
    banners_html = client.get("/admin/banners").text
    assert banners_html.index("Delete</button>") < banners_html.index("openEditBanner(this)")
    cats_html = client.get("/admin/categories").text
    assert cats_html.index("Delete</button>") < cats_html.index("openEditCat(this)")

    # Verify banner update via PUT API
    banner_id = banner_res.json()["id"]
    upd_banner = client.put(
        f"/api/admin/banners/{banner_id}",
        json={"title": "Updated Harvest Deals", "subtitle": "Flat 25% off", "display_order": 2},
        headers=headers,
    )
    assert upd_banner.status_code == 200
    assert upd_banner.json()["title"] == "Updated Harvest Deals"


def test_admin_mobile_drawer_markup_and_assets(
    client: TestClient, admin_account
) -> None:
    """Verify admin shell includes responsive slide-in drawer markup, nav items, and assets."""
    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    assert login.status_code == 200

    dash_html = client.get("/admin/dashboard").text
    for marker in (
        'id="admin-sidebar"',
        'id="admin-sidebar-overlay"',
        'id="admin-menu-toggle"',
        'id="admin-sidebar-close"',
        'href="/admin/dashboard"',
        'href="/admin/products"',
        'href="/admin/products/add"',
        'href="/admin/categories"',
        'href="/admin/orders"',
        'href="/admin/customers"',
        'href="/admin/banners"',
        'href="/admin/reports"',
        'href="/"',
        "adminLogout()",
    ):
        assert marker in dash_html

    css_res = client.get("/static/admin/css/admin.css")
    assert css_res.status_code == 200
    assert "@media (max-width: 900px)" in css_res.text
    assert ".admin-sidebar.is-open" in css_res.text
    assert ".admin-sidebar-overlay.is-open" in css_res.text

    js_res = client.get("/static/admin/js/admin.js")
    assert js_res.status_code == 200
    assert "initAdminDrawer" in js_res.text


def test_cloudinary_product_upload_set_primary_and_delete(
    client: TestClient, admin_account, db_session: Session, monkeypatch
) -> None:
    """Admin uploads go to Cloudinary when configured, store HTTPS URL, and never leak secrets."""
    secret_sentinel = "super-secret-value-never-expose"
    monkeypatch.setattr(settings, "IMAGE_STORAGE_BACKEND", "auto")
    monkeypatch.setattr(settings, "CLOUDINARY_URL", "")
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "123456789012345")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", secret_sentinel)
    monkeypatch.setattr(settings, "CLOUDINARY_FOLDER", "apna-market")

    assert settings.is_cloudinary_configured is True
    assert settings.resolved_image_storage_backend == "cloudinary"

    upload_calls: list[dict] = []
    destroy_calls: list[tuple[str, dict]] = []
    sample_urls = [
        "https://res.cloudinary.com/demo-cloud/image/upload/v1700000000/apna-market/products/mango_one.png",
        "https://res.cloudinary.com/demo-cloud/image/upload/v1700000001/apna-market/products/mango_two.png",
    ]

    def fake_upload(file_obj, **kwargs):
        upload_calls.append(kwargs)
        url = sample_urls[len(upload_calls) - 1]
        return {"secure_url": url, "public_id": f"{kwargs['folder']}/{kwargs['public_id']}"}

    def fake_destroy(public_id, **kwargs):
        destroy_calls.append((public_id, kwargs))
        return {"result": "ok"}

    monkeypatch.setattr(cloudinary.uploader, "upload", fake_upload)
    monkeypatch.setattr(cloudinary.uploader, "destroy", fake_destroy)

    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    cat_res = client.post(
        "/api/admin/categories",
        json={"name": "Fresh Fruits", "description": "Daily fruits", "display_order": 1},
        headers=headers,
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    prod_res = client.post(
        "/api/admin/products",
        json={
            "name": "Alphonso Mango",
            "category_id": cat_id,
            "original_price": "180.00",
            "discounted_price": "150.00",
            "stock_quantity": 25,
        },
        headers=headers,
    )
    assert prod_res.status_code == 201
    prod_id = prod_res.json()["id"]

    up1 = client.post(
        f"/api/admin/products/{prod_id}/images?is_primary=true",
        files={"file": ("mango1.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert up1.status_code == 201
    assert up1.json()["image_url"] == sample_urls[0]
    assert upload_calls[0]["folder"] == "apna-market/products"
    assert upload_calls[0]["resource_type"] == "image"

    up2 = client.post(
        f"/api/admin/products/{prod_id}/images?is_primary=false",
        files={"file": ("mango2.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert up2.status_code == 201
    assert up2.json()["image_url"] == sample_urls[1]
    img2_id = up2.json()["id"]

    # Switch primary image to the second uploaded Cloudinary image
    set_primary = client.patch(
        f"/api/admin/products/{prod_id}/images/{img2_id}/primary",
        headers=headers,
    )
    assert set_primary.status_code == 200
    assert set_primary.json()["is_primary"] is True

    # Simulate an old ephemeral dead /uploads/... row marked primary alongside a working Cloudinary URL
    dead_primary = ProductImage(
        product_id=prod_id,
        image_url="/uploads/products/ephemeral-missing.png",
        alt_text="Alphonso Mango",
        is_primary=True,
        display_order=99,
    )
    db_session.add(dead_primary)
    db_session.commit()

    # Customer storefront and admin pages must render Cloudinary URLs and never leak API secret
    for path in (
        f"/categories/{cat_id}",
        f"/products/{prod_id}",
        "/admin/products",
        "/admin/products/add",
        f"/admin/products/{prod_id}/edit",
    ):
        page = client.get(path)
        assert page.status_code == 200
        assert secret_sentinel not in page.text
        if path in (f"/products/{prod_id}", f"/admin/products/{prod_id}/edit"):
            assert sample_urls[0] in page.text
            assert sample_urls[1] in page.text

    # Product detail primary image avoids the dead local file and serves a working Cloudinary URL
    detail_html = client.get(f"/products/{prod_id}").text
    assert 'id="main-product-img" src="https://res.cloudinary.com/' in detail_html

    # Delete second Cloudinary image and confirm Cloudinary destroy is invoked
    del_res = client.delete(
        f"/api/admin/products/{prod_id}/images/{img2_id}",
        headers=headers,
    )
    assert del_res.status_code == 200
    assert destroy_calls
    assert destroy_calls[0][0] == "apna-market/products/mango_two"


def test_cloudinary_missing_credentials_returns_503_without_leaking_secrets(
    client: TestClient, admin_account, monkeypatch
) -> None:
    """When IMAGE_STORAGE_BACKEND=cloudinary without credentials, uploads fail cleanly with 503."""
    monkeypatch.setattr(settings, "IMAGE_STORAGE_BACKEND", "cloudinary")
    monkeypatch.setattr(settings, "CLOUDINARY_URL", "")
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "")

    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    cat_res = client.post(
        "/api/admin/categories",
        json={"name": "Dry Fruits", "description": "Almonds", "display_order": 2},
        headers=headers,
    )
    prod_res = client.post(
        "/api/admin/products",
        json={
            "name": "California Almonds",
            "category_id": cat_res.json()["id"],
            "original_price": "400.00",
            "discounted_price": "350.00",
            "stock_quantity": 10,
        },
        headers=headers,
    )
    res = client.post(
        f"/api/admin/products/{prod_res.json()['id']}/images?is_primary=true",
        files={"file": ("almond.png", _make_png_bytes(), "image/png")},
        headers=headers,
    )
    assert res.status_code == 503


def test_legacy_local_upload_and_missing_fallback_behavior(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
) -> None:
    """Existing local upload files keep working while missing category/banner paths fall back cleanly."""
    upload_dir = tmp_path / "uploads"
    cat_dir = upload_dir / "categories"
    cat_dir.mkdir(parents=True, exist_ok=True)
    (cat_dir / "existing.png").write_bytes(_make_png_bytes())
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    cat_missing = Category(
        name="Missing Img Cat",
        slug="missing-img-cat",
        image_url="/uploads/categories/missing.png",
        display_order=1,
        is_active=True,
    )
    cat_existing = Category(
        name="Existing Img Cat",
        slug="existing-img-cat",
        image_url="/uploads/categories/existing.png",
        display_order=2,
        is_active=True,
    )
    banner_missing = Banner(
        title="Dead Banner",
        subtitle="Fallback test",
        image_url="/uploads/banners/missing-banner.png",
        link_url="/#shop-by-category",
        display_order=1,
        is_active=True,
    )
    db_session.add_all([cat_missing, cat_existing, banner_missing])
    db_session.commit()

    assert cat_missing.display_image_url is None
    assert cat_existing.display_image_url == "/uploads/categories/existing.png"
    assert banner_missing.display_image_url == "/static/customer/images/banner-placeholder.svg"

    home_html = client.get("/").text
    assert "/uploads/categories/existing.png" in home_html
    assert "/uploads/categories/missing.png" not in home_html
    assert "/static/customer/images/banner-placeholder.svg" in home_html

