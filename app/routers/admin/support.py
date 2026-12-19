"""Admin Customer Support ticket management & reply API (/api/admin/support/*)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_admin
from app.models.user import AdminUser
from app.schemas.support import AdminSupportUpdateRequest, SupportTicketResponse
from app.services.support_service import (
    admin_get_support_ticket,
    admin_list_support_tickets,
    admin_update_support_ticket,
    serialize_support_ticket,
)

router = APIRouter(prefix="/api/admin/support", tags=["Admin Support"])


@router.get("/tickets", response_model=list[SupportTicketResponse])
def api_admin_list_support_tickets(
    ticket_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> list[dict]:
    tickets = admin_list_support_tickets(db, status_filter=ticket_status)
    return [serialize_support_ticket(t) for t in tickets]


@router.get("/tickets/{ticket_id}", response_model=SupportTicketResponse)
def api_admin_get_support_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    _admin: AdminUser = Depends(require_admin),
) -> dict:
    ticket = admin_get_support_ticket(db, ticket_id)
    return serialize_support_ticket(ticket)


@router.patch("/tickets/{ticket_id}", response_model=SupportTicketResponse)
def api_admin_update_support_ticket(
    ticket_id: int,
    payload: AdminSupportUpdateRequest,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin),
) -> dict:
    ticket = admin_update_support_ticket(
        db,
        admin=admin,
        ticket_id=ticket_id,
        new_status=payload.status,
        reply_message=payload.reply_message,
    )
    return serialize_support_ticket(ticket)
