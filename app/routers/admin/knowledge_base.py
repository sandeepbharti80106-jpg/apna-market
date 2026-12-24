"""Admin Product Knowledge Base & FAQ Management API (/api/admin/faqs/*)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.brand import (
    ProductFAQCreateRequest,
    ProductFAQResponse,
    ProductFAQUpdateRequest,
)
from app.services.knowledge_base_service import (
    admin_create_faq,
    admin_delete_faq,
    admin_list_faqs,
    admin_update_faq,
)

router = APIRouter(prefix="/api/admin/faqs", tags=["Admin Knowledge Base"])


@router.get("", response_model=list[ProductFAQResponse])
def admin_get_faqs(
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
):
    return admin_list_faqs(db)


@router.post("", response_model=ProductFAQResponse, status_code=status.HTTP_201_CREATED)
def admin_add_faq(
    payload: ProductFAQCreateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
):
    return admin_create_faq(db, payload.model_dump())


@router.put("/{faq_id}", response_model=ProductFAQResponse)
def admin_edit_faq(
    faq_id: int,
    payload: ProductFAQUpdateRequest,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
):
    return admin_update_faq(db, faq_id, payload.model_dump(exclude_unset=True))


@router.delete("/{faq_id}")
def admin_remove_faq(
    faq_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    admin_delete_faq(db, faq_id)
    return {"message": "FAQ entry deleted."}
