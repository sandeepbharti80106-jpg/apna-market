"""add_multivendor_shopkeepers

Revision ID: 9c2e5f1a8b40
Revises: 7b9d4e2a1f30
Create Date: 2026-12-19 23:15:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c2e5f1a8b40"
down_revision: Union[str, Sequence[str], None] = "7b9d4e2a1f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add multi-vendor shopkeepers, user role, shop ownership/approval, and order item fulfillment status."""
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("role", sa.String(length=30), server_default="customer", nullable=False)
        )
        batch_op.create_index("ix_users_role", ["role"], unique=False)

    op.create_table(
        "shopkeepers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("approval_status", sa.String(length=30), server_default="pending", nullable=False),
        sa.Column("approval_note", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by_admin_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("business_name", sa.String(length=150), nullable=False),
        sa.Column("business_phone", sa.String(length=20), nullable=False),
        sa.Column("business_address", sa.String(length=500), nullable=True),
        sa.Column("business_description", sa.Text(), nullable=True),
        sa.Column("preferred_category_id", sa.Integer(), nullable=True),
        sa.Column("commission_rate", sa.Numeric(precision=5, scale=2), server_default="0.00", nullable=False),
        sa.Column("payout_account_info", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_admin_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["preferred_category_id"], ["categories.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shopkeepers_id", "shopkeepers", ["id"], unique=False)
    op.create_index("ix_shopkeepers_user_id", "shopkeepers", ["user_id"], unique=True)
    op.create_index("ix_shopkeepers_approval_status", "shopkeepers", ["approval_status"], unique=False)
    op.create_index("ix_shopkeepers_business_name", "shopkeepers", ["business_name"], unique=False)
    op.create_index("ix_shopkeepers_preferred_category_id", "shopkeepers", ["preferred_category_id"], unique=False)
    op.create_index("ix_shopkeepers_is_deleted", "shopkeepers", ["is_deleted"], unique=False)
    op.create_index("ix_shopkeepers_status_deleted", "shopkeepers", ["approval_status", "is_deleted"], unique=False)

    with op.batch_alter_table("shops") as batch_op:
        batch_op.add_column(sa.Column("shopkeeper_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("contact_email", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("contact_phone", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("address", sa.String(length=500), nullable=True))
        batch_op.add_column(
            sa.Column("approval_status", sa.String(length=30), server_default="approved", nullable=False)
        )
        batch_op.add_column(sa.Column("commission_rate", sa.Numeric(precision=5, scale=2), nullable=True))
        batch_op.create_index("ix_shops_shopkeeper_id", ["shopkeeper_id"], unique=False)
        batch_op.create_index("ix_shops_approval_status", ["approval_status"], unique=False)
        batch_op.create_index(
            "ix_shops_keeper_active",
            ["shopkeeper_id", "approval_status", "is_active", "is_deleted"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_shops_shopkeeper_id_shopkeepers",
            "shopkeepers",
            ["shopkeeper_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("products") as batch_op:
        batch_op.create_index(
            "ix_products_shop_active",
            ["shop_id", "is_active", "is_deleted"],
            unique=False,
        )

    with op.batch_alter_table("inventory_transactions") as batch_op:
        batch_op.add_column(sa.Column("shopkeeper_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_inventory_transactions_shopkeeper_id", ["shopkeeper_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_inv_txns_shopkeeper_id_shopkeepers",
            "shopkeepers",
            ["shopkeeper_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("order_items") as batch_op:
        batch_op.add_column(
            sa.Column("item_status", sa.String(length=30), server_default="pending", nullable=False)
        )
        batch_op.create_index("ix_order_items_item_status", ["item_status"], unique=False)
        batch_op.create_index("ix_order_items_shop_order", ["shop_id", "order_id"], unique=False)

    # Backfill item_status on existing historical orders without disturbing records
    op.execute(
        sa.text(
            "UPDATE order_items SET item_status = COALESCE("
            "(SELECT orders.order_status FROM orders WHERE orders.id = order_items.order_id), 'pending')"
        )
    )


def downgrade() -> None:
    """Revert multi-vendor shopkeeper schema additions safely."""
    with op.batch_alter_table("order_items") as batch_op:
        batch_op.drop_index("ix_order_items_shop_order")
        batch_op.drop_index("ix_order_items_item_status")
        batch_op.drop_column("item_status")

    with op.batch_alter_table("inventory_transactions") as batch_op:
        batch_op.drop_constraint("fk_inv_txns_shopkeeper_id_shopkeepers", type_="foreignkey")
        batch_op.drop_index("ix_inventory_transactions_shopkeeper_id")
        batch_op.drop_column("shopkeeper_id")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_index("ix_products_shop_active")

    with op.batch_alter_table("shops") as batch_op:
        batch_op.drop_constraint("fk_shops_shopkeeper_id_shopkeepers", type_="foreignkey")
        batch_op.drop_index("ix_shops_keeper_active")
        batch_op.drop_index("ix_shops_approval_status")
        batch_op.drop_index("ix_shops_shopkeeper_id")
        batch_op.drop_column("commission_rate")
        batch_op.drop_column("approval_status")
        batch_op.drop_column("address")
        batch_op.drop_column("contact_phone")
        batch_op.drop_column("contact_email")
        batch_op.drop_column("shopkeeper_id")

    op.drop_index("ix_shopkeepers_status_deleted", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_is_deleted", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_preferred_category_id", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_business_name", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_approval_status", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_user_id", table_name="shopkeepers")
    op.drop_index("ix_shopkeepers_id", table_name="shopkeepers")
    op.drop_table("shopkeepers")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_role")
        batch_op.drop_column("role")
