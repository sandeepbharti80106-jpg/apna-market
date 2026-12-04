"""Customer wishlist REST API routes (/api/wishlist/*)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import User
from app.schemas.wishlist import WishlistAddRequest, WishlistResponse
from app.services.wishlist_service import (
    add_to_wishlist,
    get_wishlist_summary,
    move_wishlist_item_to_cart,
    remove_from_wishlist,
)

router = APIRouter(prefix="/api/wishlist", tags=["Wishlist"])


@router.get("", response_model=WishlistResponse)
def get_wishlist(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> WishlistResponse:
    return get_wishlist_summary(db, customer.id)


@router.post("/items", response_model=WishlistResponse, status_code=status.HTTP_201_CREATED)
def add_wishlist_item(
    payload: WishlistAddRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> WishlistResponse:
    return add_to_wishlist(db, user_id=customer.id, product_id=payload.product_id)


@router.delete("/items/{product_id}", response_model=WishlistResponse)
def delete_wishlist_item(
    product_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> WishlistResponse:
    return remove_from_wishlist(db, user_id=customer.id, product_id=product_id)


@router.post("/items/{product_id}/move-to-cart")
def move_to_cart(
    product_id: int,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    return move_wishlist_item_to_cart(db, user_id=customer.id, product_id=product_id)
