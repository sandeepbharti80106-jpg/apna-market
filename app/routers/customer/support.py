"""Customer Support ticket REST API routes (/api/support/*) scoped strictly to logged-in customer."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.support import (
    SupportReplyRequest,
    SupportTicketCreateRequest,
    SupportTicketResponse,
)
from app.services.support_service import (
    add_customer_reply,
    create_customer_ticket,
    get_customer_ticket,
    list_customer_tickets,
    serialize_support_ticket,
)

router = APIRouter(prefix="/api/support", tags=["Customer Support"])


@router.get("/tickets", response_model=list[SupportTicketResponse])
def api_list_my_support_tickets(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[dict]:
    tickets = list_customer_tickets(db, customer)
    return [serialize_support_ticket(t) for t in tickets]


@router.post(
    "/tickets",
    response_model=SupportTicketResponse,
    status_code=status.HTTP_201_CREATED,
)
def api_create_support_ticket(
    payload: SupportTicketCreateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    ticket = create_customer_ticket(db, customer, payload)
    return serialize_support_ticket(ticket)


@router.get("/tickets/{ticket_id}", response_model=SupportTicketResponse)
def api_get_my_support_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    ticket = get_customer_ticket(db, customer, ticket_id)
    return serialize_support_ticket(ticket)


@router.post("/tickets/{ticket_id}/reply", response_model=SupportTicketResponse)
def api_reply_my_support_ticket(
    ticket_id: int,
    payload: SupportReplyRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    ticket = add_customer_reply(db, customer, ticket_id, payload.message)
    return serialize_support_ticket(ticket)
