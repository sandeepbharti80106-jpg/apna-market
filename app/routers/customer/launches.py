"""Public AI Innovation Lab Launches and Notify Me registration APIs."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_customer_optional
from app.models.user import User
from app.schemas.launch import LaunchNotifyRequest, ProductLaunchResponse
from app.services.launch_service import (
    list_public_launches,
    register_launch_interest,
    serialize_launch,
)

router = APIRouter(prefix="/api/launches", tags=["AI Innovation Lab"])


@router.get("", response_model=list[ProductLaunchResponse])
def public_list_launches(
    own_only: bool | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict]:
    launches, counts = list_public_launches(db, own_only=own_only)
    return [serialize_launch(item, interest_count=counts.get(item.id, 0)) for item in launches]


@router.post("/{launch_id}/notify", status_code=status.HTTP_201_CREATED)
def public_notify_launch(
    launch_id: int,
    payload: LaunchNotifyRequest,
    db: Session = Depends(get_db),
    customer: User | None = Depends(get_current_customer_optional),
) -> dict:
    interest, created = register_launch_interest(
        db,
        launch_id=launch_id,
        email=payload.email,
        name=payload.name,
        notes=payload.notes,
        user=customer,
    )
    return {
        "message": (
            "Registered! We will notify you before this AI product launches."
            if created
            else "Your Notify Me preference is already saved for this launch."
        ),
        "launch_id": launch_id,
        "email": interest.email,
    }
