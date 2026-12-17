"""Customer shopping cart REST API routes (/api/cart/*)."""

from fastapi import APIRouter, Depends, Request, status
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
from app.utils.i18n import get_request_language, localize_api_message

router = APIRouter(prefix="/api/cart", tags=["Cart"])


def _localize_cart_summary(summary: CartSummaryResponse, request: Request) -> CartSummaryResponse:
    if summary.minimum_order_message:
        lang = get_request_language(request)
        if lang != "en":
            summary.minimum_order_message = localize_api_message(
                summary.minimum_order_message, lang
            )
    return summary


@router.get("", response_model=CartSummaryResponse)
def get_cart(
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return _localize_cart_summary(build_cart_summary(db, customer.id), request)


@router.post("/items", response_model=CartSummaryResponse, status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: CartAddRequest,
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return _localize_cart_summary(
        add_item_to_cart(
            db,
            user_id=customer.id,
            product_id=payload.product_id,
            quantity=payload.quantity,
        ),
        request,
    )


@router.patch("/items/{item_id}", response_model=CartSummaryResponse)
def update_cart_item(
    item_id: int,
    payload: CartUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return _localize_cart_summary(
        update_cart_item_quantity(
            db,
            user_id=customer.id,
            item_id=item_id,
            quantity=payload.quantity,
        ),
        request,
    )


@router.delete("/items/{item_id}", response_model=CartSummaryResponse)
def delete_cart_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> CartSummaryResponse:
    return _localize_cart_summary(
        remove_cart_item(db, user_id=customer.id, item_id=item_id),
        request,
    )


@router.delete("")
def empty_cart(
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    clear_cart(db, user_id=customer.id)
    lang = get_request_language(request)
    return {"message": localize_api_message("Cart cleared.", lang)}
