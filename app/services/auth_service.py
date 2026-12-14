"""Authentication, OTP verification, password reset, and admin bootstrap services."""

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.cart import Cart
from app.models.user import AdminUser, EmailOTP, User
from app.models.wishlist import Wishlist
from app.schemas.user import (
    AdminLoginRequest,
    CustomerLoginRequest,
    CustomerRegisterRequest,
)
from app.services.email_service import (
    send_password_reset_otp_email,
    send_verification_otp_email,
)
from app.utils.security import (
    create_access_token,
    generate_numeric_otp,
    hash_otp,
    hash_password,
    verify_otp_hash,
    verify_password,
)


def _create_otp_record(
    db: Session,
    *,
    email: str,
    purpose: str,
    user_id: int | None,
) -> str:
    """Invalidate older unused OTPs for (email, purpose) and issue a fresh 6-digit OTP."""
    normalized_email = email.strip().lower()
    (
        db.query(EmailOTP)
        .filter(
            EmailOTP.email == normalized_email,
            EmailOTP.purpose == purpose,
            EmailOTP.is_used.is_(False),
        )
        .update({"is_used": True, "used_at": datetime.now(timezone.utc)})
    )

    raw_otp = generate_numeric_otp(6)
    otp_record = EmailOTP(
        user_id=user_id,
        email=normalized_email,
        purpose=purpose,
        otp_hash=hash_otp(normalized_email, purpose, raw_otp),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
    )
    db.add(otp_record)
    return raw_otp


def register_customer(db: Session, payload: CustomerRegisterRequest) -> User:
    """Register a new customer account, initialize cart/wishlist, and email verification OTP."""
    email = payload.email.strip().lower()
    existing_email = db.query(User).filter(User.email == email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    existing_mobile = (
        db.query(User).filter(User.mobile_number == payload.mobile_number).first()
    )
    if existing_mobile:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this mobile number already exists.",
        )

    user = User(
        full_name=payload.full_name,
        email=email,
        mobile_number=payload.mobile_number,
        password_hash=hash_password(payload.password),
        is_email_verified=False,
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(Cart(user_id=user.id))
    db.add(Wishlist(user_id=user.id))

    otp = _create_otp_record(
        db,
        email=email,
        purpose="email_verification",
        user_id=user.id,
    )
    db.commit()
    db.refresh(user)

    send_verification_otp_email(user.email, user.full_name, otp)
    return user


def _validate_and_consume_otp(
    db: Session,
    *,
    email: str,
    purpose: str,
    otp: str,
) -> EmailOTP:
    normalized_email = email.strip().lower()
    record = (
        db.query(EmailOTP)
        .filter(
            EmailOTP.email == normalized_email,
            EmailOTP.purpose == purpose,
            EmailOTP.is_used.is_(False),
        )
        .order_by(EmailOTP.id.desc())
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP.",
        )

    now = datetime.now(timezone.utc)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        record.is_used = True
        record.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired. Please request a new one.",
        )

    if record.attempts >= 5:
        record.is_used = True
        record.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum OTP attempts exceeded. Please request a new OTP.",
        )

    if not verify_otp_hash(normalized_email, purpose, otp, record.otp_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP code.",
        )

    record.is_used = True
    record.used_at = now
    return record


def verify_customer_email(db: Session, email: str, otp: str) -> User:
    """Verify a customer's email address using a valid 6-digit OTP."""
    normalized_email = email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == normalized_email, User.is_deleted.is_(False))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer account not found.",
        )

    _validate_and_consume_otp(
        db,
        email=normalized_email,
        purpose="email_verification",
        otp=otp,
    )
    user.is_email_verified = True
    db.commit()
    db.refresh(user)
    return user


def resend_customer_otp(db: Session, email: str, purpose: str) -> None:
    """Issue a new OTP for email verification or password reset."""
    if purpose not in {"email_verification", "password_reset"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported OTP purpose.",
        )
    normalized_email = email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == normalized_email, User.is_deleted.is_(False))
        .first()
    )
    if not user:
        return

    otp = _create_otp_record(
        db,
        email=normalized_email,
        purpose=purpose,
        user_id=user.id,
    )
    db.commit()

    if purpose == "email_verification":
        sent = send_verification_otp_email(user.email, user.full_name, otp)
    else:
        sent = send_password_reset_otp_email(user.email, user.full_name, otp)

    if not sent and settings.EMAIL_BACKEND.strip().lower() == "smtp":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to send OTP email via SMTP. Check SMTP_USERNAME and Gmail App Password in .env.",
        )


def authenticate_customer(db: Session, payload: CustomerLoginRequest) -> tuple[User, str]:
    """Authenticate a customer by email and password and issue a customer JWT."""
    email = payload.email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == email, User.is_deleted.is_(False))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact support.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=user.id,
        role="customer",
        extra_claims={"email": user.email},
    )
    return user, token


def request_password_reset(db: Session, email: str) -> None:
    """Send password reset OTP without disclosing account existence."""
    resend_customer_otp(db, email=email, purpose="password_reset")


def reset_customer_password(
    db: Session,
    email: str,
    otp: str,
    new_password: str,
) -> None:
    """Validate reset OTP and update customer password hash."""
    normalized_email = email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == normalized_email, User.is_deleted.is_(False))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP.",
        )

    _validate_and_consume_otp(
        db,
        email=normalized_email,
        purpose="password_reset",
        otp=otp,
    )
    user.password_hash = hash_password(new_password)
    db.commit()


def authenticate_admin(db: Session, payload: AdminLoginRequest) -> tuple[AdminUser, str]:
    """Authenticate an administrator from the isolated admin_users table."""
    email = payload.email.strip().lower()
    admin = db.query(AdminUser).filter(AdminUser.email == email).first()
    if not admin or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials.",
        )
    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator account is deactivated.",
        )

    admin.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(admin)

    token = create_access_token(
        subject=admin.id,
        role="admin",
        extra_claims={"email": admin.email, "admin_role": admin.role},
    )
    return admin, token


def create_initial_admin(
    db: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    role: str = "super_admin",
) -> AdminUser:
    """Create or verify the initial store administrator via protected bootstrap CLI."""
    normalized_email = email.strip().lower()
    if len(password) < 10:
        raise ValueError("Administrator password must be at least 10 characters.")

    existing = db.query(AdminUser).filter(AdminUser.email == normalized_email).first()
    if existing:
        return existing

    admin = AdminUser(
        full_name=full_name.strip(),
        email=normalized_email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin
