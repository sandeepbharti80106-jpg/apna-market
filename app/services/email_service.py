"""Domain email notifications for OTP verification, password resets, and orders."""

from app.config import settings
from app.utils.email import dispatch_email


def send_verification_otp_email(to_email: str, full_name: str, otp: str) -> bool:
    """Send 6-digit email verification OTP to customer."""
    subject = f"{settings.APP_NAME} - Verify Your Email Address"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Welcome to {settings.APP_NAME}! Your email verification code is: {otp}\n"
        f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.\n\n"
        "If you did not create this account, please ignore this email."
    )
    html_body = (
        f"<p>Hello <strong>{full_name}</strong>,</p>"
        f"<p>Welcome to <strong>{settings.APP_NAME}</strong>!</p>"
        f"<p>Your email verification OTP is: "
        f"<span style='font-size:20px;font-weight:bold;letter-spacing:3px;'>{otp}</span></p>"
        f"<p>This OTP is valid for {settings.OTP_EXPIRE_MINUTES} minutes.</p>"
    )
    return dispatch_email(to_email, subject, text_body, html_body)


def send_password_reset_otp_email(to_email: str, full_name: str, otp: str) -> bool:
    """Send password reset OTP to customer."""
    subject = f"{settings.APP_NAME} - Password Reset OTP"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your password reset code is: {otp}\n"
        f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.\n\n"
        "If you did not request a password reset, please secure your account."
    )
    html_body = (
        f"<p>Hello <strong>{full_name}</strong>,</p>"
        f"<p>Your password reset OTP is: "
        f"<span style='font-size:20px;font-weight:bold;letter-spacing:3px;'>{otp}</span></p>"
        f"<p>Valid for {settings.OTP_EXPIRE_MINUTES} minutes.</p>"
    )
    return dispatch_email(to_email, subject, text_body, html_body)


def send_order_confirmation_email(
    to_email: str,
    full_name: str,
    order_number: str,
    total_amount: str,
    payment_method: str,
) -> bool:
    """Send order confirmation email notification."""
    subject = f"{settings.APP_NAME} - Order Confirmed ({order_number})"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Thank you for shopping with {settings.APP_NAME}!\n"
        f"Order Number: {order_number}\n"
        f"Payment Method: {payment_method.upper()}\n"
        f"Total Payable: {total_amount}\n\n"
        "You can track your order status anytime in My Orders."
    )
    return dispatch_email(to_email, subject, text_body)


def send_order_status_email(
    to_email: str,
    full_name: str,
    order_number: str,
    new_status: str,
) -> bool:
    """Notify customer when an admin updates or cancels their order."""
    subject = f"{settings.APP_NAME} - Order {order_number} is now {new_status.title()}"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your order {order_number} status has been updated to: {new_status.upper()}.\n"
        "Visit My Orders on Apna Market for full details."
    )
    return dispatch_email(to_email, subject, text_body)


def send_delivery_otp_email(
    to_email: str,
    full_name: str,
    order_number: str,
    masked_mobile: str,
    otp: str,
) -> bool:
    """Send 6-digit delivery confirmation OTP email alongside mobile SMS."""
    subject = f"{settings.APP_NAME} - Delivery OTP for Order {order_number}"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your order {order_number} is out for delivery!\n"
        f"Your Delivery Confirmation OTP (also sent to {masked_mobile}) is: {otp}\n"
        "Share this OTP with the delivery partner ONLY after receiving your order."
    )
    html_body = (
        f"<p>Hello <strong>{full_name}</strong>,</p>"
        f"<p>Your order <strong>{order_number}</strong> is out for delivery.</p>"
        f"<p>Delivery Confirmation OTP (sent to {masked_mobile}): "
        f"<span style='font-size:20px;font-weight:bold;letter-spacing:3px;'>{otp}</span></p>"
        "<p>Share this OTP with the delivery partner <strong>only after receiving your order</strong>.</p>"
    )
    return dispatch_email(to_email, subject, text_body, html_body)


def send_shopkeeper_status_email(
    to_email: str,
    full_name: str,
    business_name: str,
    status_label: str,
    note: str | None = None,
) -> bool:
    """Notify shopkeeper when admin approves, rejects, or suspends their vendor account."""
    subject = f"{settings.APP_NAME} - Shopkeeper Application {status_label.title()}"
    note_line = f"\nNote from Administrator: {note}\n" if note else ""
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your shopkeeper account for '{business_name}' has been marked as: {status_label.upper()}.\n"
        f"{note_line}\n"
        "Sign in at the Shopkeeper Portal on Apna Market to manage your store."
    )
    return dispatch_email(to_email, subject, text_body)
