"""Phase 5 tests for Admin dashboard pages, RBAC protection, CRUD, and Pillow uploads."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings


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

