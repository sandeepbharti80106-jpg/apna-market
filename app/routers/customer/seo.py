"""SEO XML Sitemap and Robots.txt routes."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.shop import Shop
from app.services.shop_service import product_visible_shop_clause

router = APIRouter(tags=["SEO"])


@router.get("/robots.txt", response_class=Response)
def robots_txt(request: Request) -> Response:
    base = (str(request.base_url).rstrip("/") if request else settings.BASE_URL.rstrip("/"))
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /shopkeeper/",
        "Disallow: /api/",
        f"Sitemap: {base}/sitemap.xml",
    ]
    return Response(content="\n".join(lines) + "\n", media_type="text/plain")


@router.get("/sitemap.xml", response_class=Response)
def sitemap_xml(request: Request, db: Session = Depends(get_db)) -> Response:
    base = str(request.base_url).rstrip("/") if request else settings.BASE_URL.rstrip("/")
    urls: list[str] = [
        f"{base}/catalog",
        f"{base}/brands",
        f"{base}/our-brand",
        f"{base}/innovation-lab",
        f"{base}/compare",
        f"{base}/ai-assistant",
        f"{base}/support/knowledge-base",
        f"{base}/shops",
    ]

    for (cid,) in (
        db.query(Category.id)
        .filter(Category.is_active.is_(True), Category.is_deleted.is_(False))
        .all()
    ):
        urls.append(f"{base}/categories/{cid}")

    for (slug,) in (
        db.query(Brand.slug)
        .filter(Brand.is_active.is_(True), Brand.is_deleted.is_(False))
        .all()
    ):
        urls.append(f"{base}/brands/{slug}")

    for (pid,) in (
        db.query(Product.id)
        .outerjoin(Shop, Product.shop_id == Shop.id)
        .filter(
            Product.is_active.is_(True),
            Product.is_deleted.is_(False),
            product_visible_shop_clause(),
        )
        .limit(500)
        .all()
    ):
        urls.append(f"{base}/products/{pid}")

    body = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u in urls:
        body.append(f"  <url><loc>{u}</loc></url>")
    body.append("</urlset>")
    return Response(content="\n".join(body) + "\n", media_type="application/xml")
