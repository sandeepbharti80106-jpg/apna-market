"""Phase 4 tests for wireframe customer homepage, catalog pages, and public APIs."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.banner import Banner
from app.models.category import Category
from app.models.product import Product


def _seed_storefront(db: Session) -> dict[str, int]:
    cats = {}
    for idx, name in enumerate(("Grocery", "Hardware", "Gift"), start=1):
        cat = Category(name=name, slug=name.lower(), display_order=idx, is_active=True)
        db.add(cat)
        db.flush()
        cats[name] = cat.id

        for item_no in range(1, 14):
            orig = Decimal("100.00") + Decimal(item_no * 10)
            disc = Decimal("80.00") + Decimal(item_no * 5)
            db.add(
                Product(
                    category_id=cat.id,
                    name=f"{name} Item {item_no}",
                    slug=f"{name.lower()}-item-{item_no}",
                    sku=f"{name[:3].upper()}-{item_no:03d}",
                    original_price=orig,
                    discounted_price=disc,
                    stock_quantity=15,
                    is_active=True,
                )
            )
    db.add(
        Banner(
            title="Grand Opening Deals",
            subtitle="Save up to 35% on Grocery, Hardware and Gifts",
            badge_text="MEGA SALE",
            image_url="/static/customer/images/banner-placeholder.svg",
            link_url="/#shop-by-category",
            display_order=1,
            is_active=True,
        )
    )
    db.commit()
    return cats


def test_homepage_shows_category_icon_grid_and_disables_all_products(
    client: TestClient, db_session: Session
) -> None:
    """Verify homepage shows Shop by Category icon grid and removes/disables All Products."""
    cats = _seed_storefront(db_session)
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Storefront Buyer",
            "email": "sfbuyer@example.com",
            "mobile_number": "9811100022",
            "password": "BuyerPass123",
            "confirm_password": "BuyerPass123",
        },
    )
    client.post("/api/auth/login", json={"email": "sfbuyer@example.com", "password": "BuyerPass123"})

    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text

    # Homepage heroes and multi-vendor banners are removed while Shop by Category & banners API remain intact
    assert "Shop by Category" in html
    assert "Grand Opening Deals" not in html
    assert "Grand Opening Deals" in str(client.get("/api/products/banners").json())
    assert "Grocery" in html
    assert "Hardware" in html
    assert "Gift" in html
    assert f'/categories/{cats["Grocery"]}' in html
    assert f'/categories/{cats["Hardware"]}' in html
    assert f'/categories/{cats["Gift"]}' in html

    # Homepage uses category icon tiles without All Products /products links
    assert html.count('class="category-tile"') == 3
    assert 'class="mini-product-card"' not in html
    assert "All Products" not in html
    assert 'href="/products"' not in html

    # Disabled /products catalog route returns 404
    all_products_resp = client.get("/products")
    assert all_products_resp.status_code == 404


def test_catalog_search_filter_sort_and_product_detail(
    client: TestClient, db_session: Session
) -> None:
    """Verify /search, /categories/{id}, /products/{id}, and /api/products filtering."""
    cats = _seed_storefront(db_session)

    # Empty /search redirects to homepage category grid (no All Products catalog)
    empty_search = client.get("/search", follow_redirects=False)
    assert empty_search.status_code == 302
    assert empty_search.headers["location"] == "/#shop-by-category"

    # Search query (filter sidebar removed, search bar & product cards intact)
    search_resp = client.get("/search?q=Hardware+Item+5")
    assert search_resp.status_code == 200
    assert "Hardware Item 5" in search_resp.text
    assert 'class="filter-sidebar"' not in search_resp.text
    assert "Apply Filters" not in search_resp.text

    # Category page shows all 13 items in Hardware without filter sidebar
    cat_resp = client.get(f'/categories/{cats["Hardware"]}')
    assert cat_resp.status_code == 200
    assert "13 product(s) found" in cat_resp.text
    assert 'class="filter-sidebar"' not in cat_resp.text
    assert "Apply Filters" not in cat_resp.text

    # API price range & sorting
    api_resp = client.get("/api/products?category_id=" + str(cats["Gift"]) + "&sort=price_asc&max_price=100")
    assert api_resp.status_code == 200
    payload = api_resp.json()
    assert payload["total"] >= 1
    prices = [Decimal(item["discounted_price"]) for item in payload["items"]]
    assert prices == sorted(prices)
    assert all(p <= Decimal("100") for p in prices)

    # Product detail page + related products
    first_id = payload["items"][0]["id"]
    detail_resp = client.get(f"/products/{first_id}")
    assert detail_resp.status_code == 200
    assert "Related Products in Gift" in detail_resp.text


def test_auth_pages_and_guest_redirects(client: TestClient) -> None:
    """Verify auth pages render and protected customer pages redirect guests to /login."""
    for path in ("/login", "/register", "/verify-email", "/forgot-password"):
        r = client.get(path)
        assert r.status_code == 200

    for protected in ("/cart", "/wishlist", "/checkout", "/profile", "/my-orders"):
        r = client.get(protected, follow_redirects=False)
        assert r.status_code == 302
        assert r.headers["location"].startswith("/login?next=")
