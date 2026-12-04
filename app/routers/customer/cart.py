"""Customer shopping cart REST API routes (/api/cart/*)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.cart import CartAddRequest, CartSummaryResponse, CartUpdateRequest
from app.services.cart_service import (
    add_item_to_cart,
    build_cart_summary,
    clear_cart,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("", response_model=CartSummaryResponse)
def get_cart(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return build_cart_summary(db, customer.id)


@router.post("/items", response_model=CartSummaryResponse, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartAddRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return add_item_to_cart(
        db,
        user_id=customer.id,
        product_id=payload.product_id,
        quantity=payload.quantity,
    )


@router.patch("/items/{item_id}", response_model=CartSummaryResponse)
def update_cart_item(
    item_id: int,
    payload: CartUpdateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return update_cart_item_quantity(
        db,
        user_id=customer.id,
        item_id=item_id,
        quantity=payload.quantity,
    )


@router.delete("/items/{item_id}", response_model=CartSummaryResponse)
def delete_cart_item(
    item_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return remove_cart_item(db, user_id=customer.id, item_id=item_id)


@router.delete("")
def empty_cart(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    clear_cart(db, user_id=customer.id)
    return {"message": "Cart cleared."}
