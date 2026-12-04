"""Admin promotional banner management API (/api/admin/banners/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.banner import Banner
from app.models.user import AdminUser
from app.schemas.banner import BannerCreate, BannerResponse, BannerUpdate
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/admin/banners", tags=["Admin Banners"])


@router.get("", response_model=list[BannerResponse])
def admin_list_banners(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[Banner]:
    return (
        db.query(Banner)
        .filter(Banner.is_deleted.is_(False))
        .order_by(Banner.display_order.asc(), Banner.id.desc())
        .all()
    )


@router.post("/upload-image")
async def admin_upload_banner_image(
    file: UploadFile = File(...),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    url = await validate_and_save_image(file, subfolder="banners", max_width=1920, max_height=800)
    return {"image_url": url}


@router.post("", response_model=BannerResponse, status_code=status.HTTP_201_CREATED)
def admin_create_banner(
    payload: BannerCreate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Banner:
    banner = Banner(**payload.model_dump())
    db.add(banner)
    db.commit()
    db.refresh(banner)
    return banner


@router.put("/{banner_id}", response_model=BannerResponse)
def admin_update_banner(
    banner_id: int,
    payload: BannerUpdate,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> Banner:
    banner = (
        db.query(Banner)
        .filter(Banner.id == banner_id, Banner.is_deleted.is_(False))
        .first()
    )
    if not banner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(banner, key, val)
    db.commit()
    db.refresh(banner)
    return banner


@router.delete("/{banner_id}")
def admin_delete_banner(
    banner_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    banner = (
        db.query(Banner)
        .filter(Banner.id == banner_id, Banner.is_deleted.is_(False))
        .first()
    )
    if not banner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    banner.is_deleted = True
    banner.is_active = False
    banner.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Banner deleted."}
