"""Admin category management API (/api/admin/categories/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.category import Category
from app.models.product import Product
from app.models.user import AdminUser
from app.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate
from app.utils.helpers import slugify
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/admin/categories", tags=["Admin Categories"])


@router.get("", response_model=list[CategoryResponse])
def admin_list_categories(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[Category]:
    return (
        db.query(Category)
        .filter(Category.is_deleted.is_(False))
        .order_by(Category.display_order.asc(), Category.id.asc())
        .all()
    )


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def admin_create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Category:
    clean_name = payload.name.strip()
    slug = slugify(payload.slug or clean_name)

    existing = (
        db.query(Category)
        .filter((Category.name == clean_name) | (Category.slug == slug))
        .first()
    )
    if existing:
        if existing.is_deleted:
            existing.is_deleted = False
            existing.deleted_at = None
            existing.name = clean_name
            existing.slug = slug
            existing.description = payload.description
            existing.display_order = payload.display_order
            existing.is_active = payload.is_active
            if payload.image_url:
                existing.image_url = payload.image_url
            db.commit()
            db.refresh(existing)
            return existing
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name or slug already exists.",
        )

    cat = Category(
        name=clean_name,
        slug=slug,
        description=payload.description,
        image_url=payload.image_url,
        display_order=payload.display_order,
        is_active=payload.is_active,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.put("/{category_id}", response_model=CategoryResponse)
def admin_update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Category:
    cat = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        data["name"] = data["name"].strip()
    if "slug" in data and data["slug"]:
        data["slug"] = slugify(data["slug"])

    for key, val in data.items():
        setattr(cat, key, val)

    db.commit()
    db.refresh(cat)
    return cat


@router.post("/{category_id}/image", response_model=CategoryResponse)
async def admin_upload_category_image(
    category_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Category:
    cat = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    cat.image_url = await validate_and_save_image(file, subfolder="categories")
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{category_id}")
def admin_delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    cat = (
        db.query(Category)
        .filter(Category.id == category_id, Category.is_deleted.is_(False))
        .first()
    )
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    active_products = (
        db.query(Product)
        .filter(Product.category_id == cat.id, Product.is_deleted.is_(False))
        .count()
    )
    if active_products > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete category with active products. Move or delete products first.",
        )

    cat.is_deleted = True
    cat.is_active = False
    cat.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Category deleted."}


AI_STANDARD_CATEGORIES = [
    ("AI Gadgets", "Voice hubs, neural translators & edge AI companions", 10),
    ("Smart Home Devices", "Automated lighting, security sensors & climate AI", 11),
    ("AI Wearables", "Smart rings, neural bands & HUD audio glasses", 12),
    ("AI Robotics", "Desktop companion bots & autonomous home rovers", 13),
    ("AI Accessories", "Dock stations, smart tags & fast GaN power hubs", 14),
    ("AI Educational Devices", "Interactive STEM robotics & coding kits", 15),
    ("Smart Audio Devices", "Adaptive ANC earbuds & smart desk speakers", 16),
    ("AI Productivity Gadgets", "Voice note recorders, smart pens & focus displays", 17),
    ("Our Own AI Products", "Apna Market first-party engineered smart hardware", 18),
    ("Other Brands", "Curated third-party AI gadgets from trusted partners", 19),
]


@router.post("/seed-ai")
def admin_seed_ai_categories(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    """Create missing AI & Smart Gadget categories idempotently without removing existing ones."""
    created = 0
    for name, desc, order in AI_STANDARD_CATEGORIES:
        slug = slugify(name)
        existing = (
            db.query(Category)
            .filter((Category.name == name) | (Category.slug == slug))
            .first()
        )
        if existing:
            if existing.is_deleted:
                existing.is_deleted = False
                existing.is_active = True
                existing.deleted_at = None
                existing.description = desc
                created += 1
            continue
        db.add(
            Category(
                name=name,
                slug=slug,
                description=desc,
                display_order=order,
                is_active=True,
            )
        )
        created += 1
    db.commit()
    return {"message": f"Added {created} AI category entries.", "created": created}
