"""Admin Innovation Lab / Upcoming Product Launches API (/api/admin/launches/*)."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.ai_catalog import ProductLaunch
from app.models.user import AdminUser
from app.schemas.launch import (
    ProductLaunchCreateRequest,
    ProductLaunchResponse,
    ProductLaunchUpdateRequest,
)
from app.services.launch_service import (
    admin_create_launch,
    admin_delete_launch,
    admin_update_launch,
    list_admin_launches,
    serialize_launch,
)
from app.utils.images import validate_and_save_image

router = APIRouter(prefix="/api/admin/launches", tags=["Admin Launches"])


@router.get("", response_model=list[ProductLaunchResponse])
def admin_get_launches(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    launches, counts = list_admin_launches(db)
    return [serialize_launch(item, interest_count=counts.get(item.id, 0)) for item in launches]


@router.post("", response_model=ProductLaunchResponse, status_code=status.HTTP_201_CREATED)
def admin_add_launch(
    payload: ProductLaunchCreateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    launch = admin_create_launch(db, payload.model_dump())
    return serialize_launch(launch, interest_count=0)


@router.put("/{launch_id}", response_model=ProductLaunchResponse)
def admin_edit_launch(
    launch_id: int,
    payload: ProductLaunchUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    launch = admin_update_launch(db, launch_id, payload.model_dump(exclude_unset=True))
    _, counts = list_admin_launches(db)
    return serialize_launch(launch, interest_count=counts.get(launch.id, 0))


@router.post("/{launch_id}/image", response_model=ProductLaunchResponse)
async def admin_upload_launch_image(
    launch_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    launch = db.query(ProductLaunch).filter(ProductLaunch.id == launch_id).first()
    if not launch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Product launch concept not found."
        )
    launch.prototype_image_url = await validate_and_save_image(file, subfolder="launches")
    db.commit()
    db.refresh(launch)
    _, counts = list_admin_launches(db)
    return serialize_launch(launch, interest_count=counts.get(launch.id, 0))


@router.delete("/{launch_id}")
def admin_remove_launch(
    launch_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    admin_delete_launch(db, launch_id)
    return {"message": "Product launch concept deleted."}
