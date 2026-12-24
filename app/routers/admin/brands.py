"""Admin Brand Management API (/api/admin/brands/*)."""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.brand import Brand
from app.models.user import AdminUser
from app.schemas.brand import BrandCreateRequest, BrandResponse, BrandUpdateRequest
from app.services.brand_service import (
    admin_create_brand,
    admin_delete_brand,
    admin_list_brands,
    admin_update_brand,
    serialize_brand,
)
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/admin/brands", tags=["Admin Brands"])


@router.get("", response_model=list[BrandResponse])
def admin_get_brands(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    brands, counts = admin_list_brands(db, q=q)
    return [serialize_brand(b, product_count=counts.get(b.id, 0)) for b in brands]


@router.post("", response_model=BrandResponse, status_code=status.HTTP_201_CREATED)
def admin_add_brand(
    payload: BrandCreateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    brand = admin_create_brand(
        db,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        logo_url=payload.logo_url,
        website_url=payload.website_url,
        is_own_brand=payload.is_own_brand,
        is_active=payload.is_active,
    )
    return serialize_brand(brand, product_count=0)


@router.put("/{brand_id}", response_model=BrandResponse)
def admin_edit_brand(
    brand_id: int,
    payload: BrandUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    brand = admin_update_brand(db, brand_id, payload.model_dump(exclude_unset=True))
    _, counts = admin_list_brands(db)
    return serialize_brand(brand, product_count=counts.get(brand.id, 0))


@router.post("/{brand_id}/logo", response_model=BrandResponse)
async def admin_upload_brand_logo(
    brand_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    brand = (
        db.query(Brand)
        .filter(Brand.id == brand_id, Brand.is_deleted.is_(False))
        .first()
    )
    if not brand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand not found.")
    brand.logo_url = await validate_and_save_image(file, subfolder="brands")
    db.commit()
    db.refresh(brand)
    _, counts = admin_list_brands(db)
    return serialize_brand(brand, product_count=counts.get(brand.id, 0))


@router.delete("/{brand_id}")
def admin_remove_brand(
    brand_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    return admin_delete_brand(db, brand_id)
