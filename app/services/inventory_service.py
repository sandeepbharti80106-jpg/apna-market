"""Inventory management service ensuring atomic stock updates and audit trails."""

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.models.product import InventoryTransaction, Product


def adjust_product_stock(
    db: Session,
    *,
    product: Product,
    quantity_delta: int,
    change_type: str,
    note: str | None = None,
    admin_id: int | None = None,
    shopkeeper_id: int | None = None,
    order_id: int | None = None,
) -> InventoryTransaction:
    """Apply a stock delta atomically at SQL level, preventing negative stock and recording audit trail."""
    if quantity_delta == 0:
        db.expire(product, ["stock_quantity"])
        db.refresh(product)
        previous_stock = product.stock_quantity
        new_stock = previous_stock
    elif quantity_delta < 0:
        needed = -quantity_delta
        stmt = (
            update(Product)
            .where(Product.id == product.id, Product.stock_quantity >= needed)
            .values(stock_quantity=Product.stock_quantity - needed)
            .returning(Product.stock_quantity)
            .execution_options(synchronize_session=False)
        )
        row = db.execute(stmt).first()
        db.expire(product, ["stock_quantity"])
        db.refresh(product)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock for '{product.name}'. Available: {product.stock_quantity}.",
            )
        new_stock = int(row[0])
        previous_stock = new_stock + needed
    else:
        stmt = (
            update(Product)
            .where(Product.id == product.id)
            .values(stock_quantity=Product.stock_quantity + quantity_delta)
            .returning(Product.stock_quantity)
            .execution_options(synchronize_session=False)
        )
        row = db.execute(stmt).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product '{product.name}' not found.",
            )
        db.expire(product, ["stock_quantity"])
        db.refresh(product)
        new_stock = int(row[0])
        previous_stock = new_stock - quantity_delta

    txn = InventoryTransaction(
        product_id=product.id,
        admin_id=admin_id,
        shopkeeper_id=shopkeeper_id,
        order_id=order_id,
        change_type=change_type,
        quantity_delta=quantity_delta,
        previous_stock=previous_stock,
        new_stock=new_stock,
        note=note,
    )
    db.add(txn)
    return txn


def get_low_stock_products(db: Session, *, limit: int = 25) -> list[Product]:
    """Return active non-deleted products whose stock is at or below threshold."""
    return (
        db.query(Product)
        .filter(
            Product.is_deleted.is_(False),
            Product.is_active.is_(True),
            Product.stock_quantity <= Product.low_stock_threshold,
        )
        .order_by(Product.stock_quantity.asc(), Product.id.asc())
        .limit(limit)
        .all()
    )


def get_default_low_stock_threshold() -> int:
    return settings.LOW_STOCK_THRESHOLD
