"""Phase 2 tests for SQLAlchemy models, constraints, schemas, and Alembic migrations."""

from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database import build_engine
from app.models import (
    Address,
    AdminUser,
    Banner,
    Cart,
    CartItem,
    Category,
    EmailOTP,
    InventoryTransaction,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductImage,
    User,
    Wishlist,
    WishlistItem,
)
from app.schemas.product import ProductCreate
from app.schemas.user import CustomerRegisterRequest


EXPECTED_TABLES = {
    "users",
    "admin_users",
    "shopkeepers",
    "addresses",
    "email_otps",
    "categories",
    "shops",
    "products",
    "product_images",
    "inventory_transactions",
    "banners",
    "carts",
    "cart_items",
    "wishlists",
    "wishlist_items",
    "orders",
    "order_items",
    "payments",
    "store_settings",
}


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    """Verify Alembic initial migration creates and cleanly drops all 16 tables."""
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file}"
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = db_url

    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    eng = build_engine(db_url)
    insp = inspect(eng)
    tables = set(insp.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    eng.dispose()

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert down.returncode == 0, down.stderr

    eng2 = build_engine(db_url)
    tables_after = set(inspect(eng2).get_table_names())
    assert EXPECTED_TABLES.isdisjoint(tables_after)
    eng2.dispose()


def test_orm_models_relationships_and_constraints(tmp_path: Path) -> None:
    """Verify ORM relationships, Decimal prices, and database check constraints."""
    db_url = f"sqlite:///{tmp_path / 'orm_test.db'}"
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = db_url
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)

    eng = build_engine(db_url)
    Session = sessionmaker(bind=eng)
    with Session() as db:
        cat = Category(name="Grocery", slug="grocery", display_order=1)
        db.add(cat)
        db.flush()

        prod = Product(
            category_id=cat.id,
            name="Basmati Rice 1kg",
            slug="basmati-rice-1kg",
            sku="GRC-001",
            original_price=Decimal("120.00"),
            discounted_price=Decimal("96.00"),
            stock_quantity=25,
        )
        db.add(prod)
        db.flush()
        assert prod.discount_percentage == 20

        img = ProductImage(product_id=prod.id, image_url="/uploads/products/rice.png", is_primary=True)
        db.add(img)

        user = User(
            full_name="Aarav Sharma",
            email="aarav@example.com",
            mobile_number="9876543210",
            password_hash="hashed_pw_value",
        )
        admin = AdminUser(
            full_name="Store Owner",
            email="owner@apnamarket.com",
            password_hash="hashed_admin_pw",
        )
        db.add_all([user, admin])
        db.flush()

        addr = Address(
            user_id=user.id,
            full_name="Aarav Sharma",
            mobile_number="9876543210",
            address_line1="42 MG Road",
            city="Pune",
            state="Maharashtra",
            pincode="411001",
        )
        cart = Cart(user_id=user.id)
        wishlist = Wishlist(user_id=user.id)
        banner = Banner(title="Diwali Sale", image_url="/uploads/banners/diwali.png")
        otp = EmailOTP(
            user_id=user.id,
            email=user.email,
            purpose="email_verification",
            otp_hash="hashed_otp",
            expires_at=user.created_at,
        )
        db.add_all([addr, cart, wishlist, banner, otp])
        db.flush()

        db.add(CartItem(cart_id=cart.id, product_id=prod.id, quantity=2))
        db.add(WishlistItem(wishlist_id=wishlist.id, product_id=prod.id))
        order = Order(
            order_number="AM-TEST-001",
            user_id=user.id,
            address_id=addr.id,
            shipping_full_name=addr.full_name,
            shipping_mobile=addr.mobile_number,
            shipping_address_line1=addr.address_line1,
            shipping_city=addr.city,
            shipping_state=addr.state,
            shipping_pincode=addr.pincode,
            payment_method="cod",
            subtotal_mrp=Decimal("240.00"),
            discount_amount=Decimal("48.00"),
            subtotal=Decimal("192.00"),
            shipping_charge=Decimal("49.00"),
            total_amount=Decimal("241.00"),
        )
        db.add(order)
        db.flush()

        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                product_name=prod.name,
                product_sku=prod.sku,
                quantity=2,
                original_unit_price=Decimal("120.00"),
                unit_price=Decimal("96.00"),
                line_total=Decimal("192.00"),
            )
        )
        db.add(
            Payment(
                order_id=order.id,
                user_id=user.id,
                gateway="cod",
                payment_method="cod",
                amount=Decimal("241.00"),
                status="pending",
            )
        )
        db.add(
            InventoryTransaction(
                product_id=prod.id,
                admin_id=admin.id,
                order_id=order.id,
                change_type="order_deduction",
                quantity_delta=-2,
                previous_stock=25,
                new_stock=23,
            )
        )
        db.commit()

        # Check database-level stock check constraint
        bad_prod = Product(
            category_id=cat.id,
            name="Bad Stock",
            slug="bad-stock",
            sku="BAD-001",
            original_price=Decimal("50.00"),
            discounted_price=Decimal("40.00"),
            stock_quantity=-1,
        )
        db.add(bad_prod)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    eng.dispose()


def test_pydantic_schema_validations() -> None:
    """Verify Pydantic validation rules for registration and product pricing."""
    with pytest.raises(ValidationError):
        CustomerRegisterRequest(
            full_name="Test User",
            email="test@example.com",
            mobile_number="9876543210",
            password="Password1",
            confirm_password="Password2",
        )

    with pytest.raises(ValidationError):
        ProductCreate(
            category_id=1,
            name="Invalid Price Product",
            original_price=Decimal("50.00"),
            discounted_price=Decimal("60.00"),
            stock_quantity=10,
        )
