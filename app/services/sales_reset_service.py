"""Secure verified backup and atomic transaction service for Admin Sales Data Reset."""

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import secrets

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.product import InventoryTransaction
from app.models.returns import ReturnHistory, ReturnRequest
from app.models.warranty import ProductRegistration, WarrantyClaim

RESET_CONFIRMATION_PHRASE = "RESET SALES"


def _serialize_value(val):
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    return val


def _row_to_dict(obj, columns: tuple[str, ...]) -> dict:
    return {col: _serialize_value(getattr(obj, col)) for col in columns}


def create_verified_sales_backup(db: Session, *, admin_email: str) -> dict:
    """Export all transactional sales records to disk, verify integrity via SHA-256 read-back, and return receipt."""
    backup_dir: Path = settings.backup_path
    backup_dir.mkdir(parents=True, exist_ok=True)

    orders = db.query(Order).order_by(Order.id.asc()).all()
    order_items = db.query(OrderItem).order_by(OrderItem.id.asc()).all()
    payments = db.query(Payment).order_by(Payment.id.asc()).all()
    inv_txns = (
        db.query(InventoryTransaction)
        .filter(InventoryTransaction.order_id.is_not(None))
        .order_by(InventoryTransaction.id.asc())
        .all()
    )

    data_section = {
        "orders": [
            _row_to_dict(
                o,
                (
                    "id",
                    "order_number",
                    "user_id",
                    "address_id",
                    "shipping_full_name",
                    "shipping_mobile",
                    "shipping_address_line1",
                    "shipping_city",
                    "shipping_state",
                    "shipping_pincode",
                    "payment_method",
                    "order_status",
                    "payment_status",
                    "subtotal_mrp",
                    "discount_amount",
                    "subtotal",
                    "shipping_charge",
                    "total_amount",
                    "created_at",
                ),
            )
            for o in orders
        ],
        "order_items": [
            _row_to_dict(
                oi,
                (
                    "id",
                    "order_id",
                    "product_id",
                    "shop_id",
                    "shop_name",
                    "product_name",
                    "product_sku",
                    "quantity",
                    "original_unit_price",
                    "unit_price",
                    "line_total",
                ),
            )
            for oi in order_items
        ],
        "payments": [
            _row_to_dict(
                p,
                (
                    "id",
                    "order_id",
                    "user_id",
                    "gateway",
                    "payment_method",
                    "amount",
                    "currency",
                    "status",
                    "gateway_order_id",
                    "gateway_payment_id",
                    "paid_at",
                ),
            )
            for p in payments
        ],
        "order_inventory_transactions": [
            _row_to_dict(
                t,
                ("id", "product_id", "order_id", "change_type", "quantity_delta", "previous_stock", "new_stock"),
            )
            for t in inv_txns
        ],
    }

    canonical_bytes = json.dumps(
        data_section, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    expected_sha256 = hashlib.sha256(canonical_bytes).hexdigest()

    now = datetime.now(timezone.utc)
    filename = f"sales-backup-{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}.json"
    final_path = backup_dir / filename
    tmp_path = backup_dir / f".{filename}.tmp"

    envelope = {
        "backup_version": 1,
        "created_at": now.isoformat(),
        "triggered_by_admin": admin_email,
        "counts": {
            "orders": len(orders),
            "order_items": len(order_items),
            "payments": len(payments),
            "order_inventory_transactions": len(inv_txns),
        },
        "sha256": expected_sha256,
        "data": data_section,
    }

    try:
        raw_json = json.dumps(envelope, indent=2, ensure_ascii=False)
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(raw_json)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, final_path)

        # Explicitly verify written backup before acknowledging success
        reloaded = json.loads(final_path.read_text(encoding="utf-8"))
        verify_bytes = json.dumps(
            reloaded["data"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        actual_sha256 = hashlib.sha256(verify_bytes).hexdigest()
        if actual_sha256 != expected_sha256:
            raise ValueError("Backup verification checksum mismatch.")
        if (
            len(reloaded["data"]["orders"]) != len(orders)
            or len(reloaded["data"]["order_items"]) != len(order_items)
            or len(reloaded["data"]["payments"]) != len(payments)
        ):
            raise ValueError("Backup verification row count mismatch.")
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Backup creation or verification failed: {exc}") from exc

    return {
        "backup_file": str(final_path),
        "backup_sha256": expected_sha256,
        "orders": len(orders),
        "order_items": len(order_items),
        "payments": len(payments),
    }


def reset_sales_data(
    db: Session,
    *,
    admin_email: str,
    confirmation_phrase: str,
) -> dict:
    """Verify confirmation phrase, create verified backup, and clear sales records atomically."""
    if confirmation_phrase != RESET_CONFIRMATION_PHRASE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid confirmation phrase. Type exactly '{RESET_CONFIRMATION_PHRASE}' to proceed.",
        )

    try:
        backup_info = create_verified_sales_backup(db, admin_email=admin_email)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sales reset aborted because pre-reset backup failed: {exc}",
        ) from exc

    try:
        # Detach inventory transactions linked to deleted orders without modifying Product.stock_quantity
        db.query(InventoryTransaction).filter(InventoryTransaction.order_id.is_not(None)).update(
            {"order_id": None}, synchronize_session=False
        )
        # Remove order-deduction/restore audit rows? Keep non-order rows & delete in FK-safe order
        db.query(ReturnHistory).delete(synchronize_session=False)
        db.query(ReturnRequest).delete(synchronize_session=False)
        db.query(WarrantyClaim).delete(synchronize_session=False)
        db.query(ProductRegistration).delete(synchronize_session=False)
        payments_cleared = int(db.query(Payment).delete(synchronize_session=False) or 0)
        items_cleared = int(db.query(OrderItem).delete(synchronize_session=False) or 0)
        orders_cleared = int(db.query(Order).delete(synchronize_session=False) or 0)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset sales data. All changes were rolled back.",
        ) from exc

    return {
        "message": (
            f"Sales data reset successfully. Verified backup created and cleared "
            f"{orders_cleared} order(s), {items_cleared} order item(s), and {payments_cleared} payment(s)."
        ),
        "backup_file": backup_info["backup_file"],
        "backup_sha256": backup_info["backup_sha256"],
        "orders_cleared": orders_cleared,
        "order_items_cleared": items_cleared,
        "payments_cleared": payments_cleared,
        "redirect_url": f"/admin/dashboard?reset_success=1&orders_cleared={orders_cleared}",
    }
