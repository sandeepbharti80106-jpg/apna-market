"""Customer profile, password change, and delivery address REST APIs (/api/profile/*)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.permissions import require_customer
from app.models.user import Address, User
from app.schemas.user import (
    AddressCreateRequest,
    AddressResponse,
    AddressUpdateRequest,
    ChangePasswordRequest,
    CustomerResponse,
    ProfileUpdateRequest,
)
from app.services.session_service import revoke_all_user_sessions
from app.utils.i18n import get_request_language, localize_api_message
from app.utils.security import (
    CUSTOMER_COOKIE_NAME,
    decode_access_token_ignore_exp,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/profile", tags=["Customer Profile"])


@router.get("", response_model=CustomerResponse)
def get_my_profile(customer: User = Depends(require_customer)) -> User:
    return customer


@router.put("", response_model=CustomerResponse)
def update_my_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> User:
    existing_mobile = (
        db.query(User)
        .filter(
            User.mobile_number == payload.mobile_number,
            User.id != customer.id,
        )
        .first()
    )
    if existing_mobile:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This mobile number is already linked to another account.",
        )

    customer.full_name = payload.full_name.strip()
    customer.mobile_number = payload.mobile_number
    db.commit()
    db.refresh(customer)
    return customer


@router.post("/change-password")
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    if not verify_password(payload.current_password, customer.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    customer.password_hash = hash_password(payload.new_password)
    raw_tok = request.headers.get("authorization", "")
    if raw_tok.lower().startswith("bearer "):
        tok = raw_tok[7:].strip()
    else:
        tok = request.cookies.get(CUSTOMER_COOKIE_NAME)
    claims = decode_access_token_ignore_exp(tok) if tok else None
    current_sid = str(claims["sid"]) if claims and claims.get("sid") else None
    revoke_all_user_sessions(
        db,
        user_id=customer.id,
        reason="password_changed",
        exclude_session_id=current_sid,
    )
    db.commit()
    return {
        "message": localize_api_message(
            "Password changed successfully.", get_request_language(request)
        )
    }


@router.get("/addresses", response_model=list[AddressResponse])
def list_my_addresses(
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> list[Address]:
    return (
        db.query(Address)
        .filter(Address.user_id == customer.id, Address.is_deleted.is_(False))
        .order_by(Address.is_default.desc(), Address.id.desc())
        .all()
    )


@router.post("/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Address:
    existing_count = (
        db.query(Address)
        .filter(Address.user_id == customer.id, Address.is_deleted.is_(False))
        .count()
    )
    make_default = payload.is_default or existing_count == 0
    if make_default:
        (
            db.query(Address)
            .filter(Address.user_id == customer.id, Address.is_deleted.is_(False))
            .update({"is_default": False})
        )

    address = Address(
        user_id=customer.id,
        full_name=payload.full_name.strip(),
        mobile_number=payload.mobile_number,
        address_line1=payload.address_line1.strip(),
        address_line2=payload.address_line2.strip() if payload.address_line2 else None,
        landmark=payload.landmark.strip() if payload.landmark else None,
        city=payload.city.strip(),
        state=payload.state.strip(),
        pincode=payload.pincode.strip(),
        address_type=payload.address_type,
        is_default=make_default,
    )
    db.add(address)
    db.commit()
    db.refresh(address)
    return address


@router.put("/addresses/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: int,
    payload: AddressUpdateRequest,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> Address:
    address = (
        db.query(Address)
        .filter(
            Address.id == address_id,
            Address.user_id == customer.id,
            Address.is_deleted.is_(False),
        )
        .first()
    )
    if not address:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    if payload.is_default:
        (
            db.query(Address)
            .filter(
                Address.user_id == customer.id,
                Address.id != address.id,
                Address.is_deleted.is_(False),
            )
            .update({"is_default": False})
        )

    address.full_name = payload.full_name.strip()
    address.mobile_number = payload.mobile_number
    address.address_line1 = payload.address_line1.strip()
    address.address_line2 = payload.address_line2.strip() if payload.address_line2 else None
    address.landmark = payload.landmark.strip() if payload.landmark else None
    address.city = payload.city.strip()
    address.state = payload.state.strip()
    address.pincode = payload.pincode.strip()
    address.address_type = payload.address_type
    address.is_default = payload.is_default
    db.commit()
    db.refresh(address)
    return address


@router.delete("/addresses/{address_id}")
def delete_address(
    address_id: int,
    request: Request,
    db: Session = Depends(get_db),
    customer: User = Depends(require_customer),
) -> dict:
    address = (
        db.query(Address)
        .filter(
            Address.id == address_id,
            Address.user_id == customer.id,
            Address.is_deleted.is_(False),
        )
        .first()
    )
    if not address:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")

    address.is_deleted = True
    address.is_default = False
    address.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": localize_api_message("Address deleted.", get_request_language(request))}
