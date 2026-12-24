"""Customer support ticket & admin reply service with strict customer ownership isolation."""

from datetime import datetime, timezone
import secrets

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order
from app.models.product import Product
from app.models.support import SUPPORT_STATUSES, SupportMessage, SupportTicket
from app.models.user import AdminUser, User
from app.schemas.support import SupportTicketCreateRequest


def _generate_ticket_number(db: Session) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    for _ in range(10):
        candidate = f"AM-TKT-{date_part}-{secrets.token_hex(3).upper()}"
        exists = db.query(SupportTicket.id).filter(SupportTicket.ticket_number == candidate).first()
        if not exists:
            return candidate
    raise RuntimeError("Unable to generate unique support ticket number.")


def serialize_support_ticket(ticket: SupportTicket) -> dict:
    """Serialize ticket and message thread cleanly without exposing sensitive user fields."""
    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "user_id": ticket.user_id,
        "order_id": ticket.order_id,
        "order_number": ticket.order.order_number if ticket.order else None,
        "product_id": ticket.product_id,
        "product_name": ticket.product.name if ticket.product else None,
        "category": ticket.category,
        "subject": ticket.subject,
        "description": ticket.description,
        "status": ticket.status,
        "last_reply_at": ticket.last_reply_at,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
        "messages": [
            {
                "id": m.id,
                "ticket_id": m.ticket_id,
                "sender_role": m.sender_role,
                "sender_name": m.sender_name,
                "message": m.message,
                "created_at": m.created_at,
            }
            for m in ticket.messages
        ],
    }


def list_customer_tickets(db: Session, customer: User) -> list[SupportTicket]:
    """List support tickets strictly owned by customer."""
    return (
        db.query(SupportTicket)
        .options(joinedload(SupportTicket.messages), joinedload(SupportTicket.order), joinedload(SupportTicket.product))
        .filter(SupportTicket.user_id == customer.id)
        .order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
        .all()
    )


def get_customer_ticket(db: Session, customer: User, ticket_id: int) -> SupportTicket:
    """Fetch a single support ticket verifying customer ownership (prevents IDOR)."""
    ticket = (
        db.query(SupportTicket)
        .options(joinedload(SupportTicket.messages), joinedload(SupportTicket.order), joinedload(SupportTicket.product))
        .filter(SupportTicket.id == ticket_id, SupportTicket.user_id == customer.id)
        .execution_options(populate_existing=True)
        .first()
    )
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Support ticket not found.",
        )
    return ticket


def create_customer_ticket(
    db: Session, customer: User, payload: SupportTicketCreateRequest
) -> SupportTicket:
    """Create a support ticket for customer, validating any linked order belongs to customer."""
    linked_order: Order | None = None
    if payload.order_id is not None:
        linked_order = (
            db.query(Order)
            .filter(Order.id == payload.order_id, Order.user_id == customer.id)
            .first()
        )
        if not linked_order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected order was not found in your account.",
            )

    linked_product: Product | None = None
    if payload.product_id is not None:
        linked_product = (
            db.query(Product)
            .filter(Product.id == payload.product_id, Product.is_deleted.is_(False))
            .first()
        )
        if not linked_product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found.",
            )

    now = datetime.now(timezone.utc)
    ticket = SupportTicket(
        ticket_number=_generate_ticket_number(db),
        user_id=customer.id,
        order_id=linked_order.id if linked_order else None,
        product_id=linked_product.id if linked_product else None,
        category=payload.category,
        subject=payload.subject,
        description=payload.description,
        status="open",
        last_reply_at=now,
    )
    db.add(ticket)
    db.flush()

    db.add(
        SupportMessage(
            ticket_id=ticket.id,
            sender_role="customer",
            sender_user_id=customer.id,
            sender_name=customer.full_name,
            message=payload.description,
        )
    )
    db.commit()
    return get_customer_ticket(db, customer, ticket.id)


def add_customer_reply(
    db: Session, customer: User, ticket_id: int, message: str
) -> SupportTicket:
    """Append a customer reply to an owned support ticket."""
    ticket = get_customer_ticket(db, customer, ticket_id)
    if ticket.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Closed support tickets cannot receive new replies. Please create a new ticket.",
        )

    now = datetime.now(timezone.utc)
    db.add(
        SupportMessage(
            ticket_id=ticket.id,
            sender_role="customer",
            sender_user_id=customer.id,
            sender_name=customer.full_name,
            message=message.strip(),
        )
    )
    if ticket.status == "resolved":
        ticket.status = "open"
    ticket.last_reply_at = now
    db.commit()
    db.expire(ticket, ["messages"])
    return get_customer_ticket(db, customer, ticket.id)


def admin_list_support_tickets(
    db: Session, *, status_filter: str | None = None
) -> list[SupportTicket]:
    """List all customer support tickets for Administrator console."""
    query = db.query(SupportTicket).options(
        joinedload(SupportTicket.messages),
        joinedload(SupportTicket.order),
        joinedload(SupportTicket.product),
        joinedload(SupportTicket.user),
    )
    if status_filter and status_filter in SUPPORT_STATUSES:
        query = query.filter(SupportTicket.status == status_filter)
    return query.order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc()).all()


def admin_get_support_ticket(db: Session, ticket_id: int) -> SupportTicket:
    ticket = (
        db.query(SupportTicket)
        .options(
            joinedload(SupportTicket.messages),
            joinedload(SupportTicket.order),
            joinedload(SupportTicket.product),
            joinedload(SupportTicket.user),
        )
        .filter(SupportTicket.id == ticket_id)
        .execution_options(populate_existing=True)
        .first()
    )
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Support ticket not found.",
        )
    return ticket


def admin_update_support_ticket(
    db: Session,
    *,
    admin: AdminUser,
    ticket_id: int,
    new_status: str | None = None,
    reply_message: str | None = None,
) -> SupportTicket:
    """Allow Admin to update ticket status and/or post a support reply."""
    ticket = admin_get_support_ticket(db, ticket_id)
    now = datetime.now(timezone.utc)

    if reply_message and reply_message.strip():
        db.add(
            SupportMessage(
                ticket_id=ticket.id,
                sender_role="admin",
                sender_admin_id=admin.id,
                sender_name=f"Apna Market Support ({admin.full_name})",
                message=reply_message.strip(),
            )
        )
        ticket.last_reply_at = now
        if new_status is None and ticket.status == "open":
            ticket.status = "in_progress"

    if new_status is not None:
        if new_status not in SUPPORT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid support ticket status.",
            )
        ticket.status = new_status

    db.commit()
    db.expire(ticket, ["messages"])
    return admin_get_support_ticket(db, ticket.id)
