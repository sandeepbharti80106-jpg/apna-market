"""add_shops_and_dynamic_shipping

Revision ID: 7b9d4e2a1f30
Revises: 4f8a2c9e7b10
Create Date: 2026-12-18 12:45:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7b9d4e2a1f30"
down_revision: Union[str, Sequence[str], None] = "4f8a2c9e7b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create shops table, link products/order_items, and add editable shipping tier columns."""
    op.create_table(
        "shops",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("logo_url", sa.String(length=500), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shops_id", "shops", ["id"], unique=False)
    op.create_index("ix_shops_name", "shops", ["name"], unique=False)
    op.create_index("ix_shops_slug", "shops", ["slug"], unique=True)
    op.create_index("ix_shops_category_id", "shops", ["category_id"], unique=False)
    op.create_index("ix_shops_is_active", "shops", ["is_active"], unique=False)
    op.create_index("ix_shops_is_deleted", "shops", ["is_deleted"], unique=False)
    op.create_index("ix_shops_category_active", "shops", ["category_id", "is_active", "is_deleted"], unique=False)

    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("shop_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_products_shop_id", ["shop_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_products_shop_id_shops",
            "shops",
            ["shop_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("order_items") as batch_op:
        batch_op.add_column(sa.Column("shop_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("shop_name", sa.String(length=150), nullable=True))
        batch_op.create_index("ix_order_items_shop_id", ["shop_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_order_items_shop_id_shops",
            "shops",
            ["shop_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("store_settings") as batch_op:
        batch_op.add_column(sa.Column("shipping_tier1_min", sa.Numeric(precision=12, scale=2), server_default="100.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier1_max", sa.Numeric(precision=12, scale=2), server_default="150.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier1_charge", sa.Numeric(precision=12, scale=2), server_default="9.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier2_min", sa.Numeric(precision=12, scale=2), server_default="150.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier2_max", sa.Numeric(precision=12, scale=2), server_default="250.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier2_charge", sa.Numeric(precision=12, scale=2), server_default="19.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier3_min", sa.Numeric(precision=12, scale=2), server_default="250.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier3_max", sa.Numeric(precision=12, scale=2), server_default="350.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier3_charge", sa.Numeric(precision=12, scale=2), server_default="29.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier4_min", sa.Numeric(precision=12, scale=2), server_default="350.00", nullable=False))
        batch_op.add_column(sa.Column("shipping_tier4_charge", sa.Numeric(precision=12, scale=2), server_default="39.00", nullable=False))
        batch_op.create_check_constraint("ck_store_settings_t1_min_nonneg", "shipping_tier1_min >= 0")
        batch_op.create_check_constraint("ck_store_settings_t1_max_nonneg", "shipping_tier1_max >= 0")
        batch_op.create_check_constraint("ck_store_settings_t1_chg_nonneg", "shipping_tier1_charge >= 0")
        batch_op.create_check_constraint("ck_store_settings_t2_min_nonneg", "shipping_tier2_min >= 0")
        batch_op.create_check_constraint("ck_store_settings_t2_max_nonneg", "shipping_tier2_max >= 0")
        batch_op.create_check_constraint("ck_store_settings_t2_chg_nonneg", "shipping_tier2_charge >= 0")
        batch_op.create_check_constraint("ck_store_settings_t3_min_nonneg", "shipping_tier3_min >= 0")
        batch_op.create_check_constraint("ck_store_settings_t3_max_nonneg", "shipping_tier3_max >= 0")
        batch_op.create_check_constraint("ck_store_settings_t3_chg_nonneg", "shipping_tier3_charge >= 0")
        batch_op.create_check_constraint("ck_store_settings_t4_min_nonneg", "shipping_tier4_min >= 0")
        batch_op.create_check_constraint("ck_store_settings_t4_chg_nonneg", "shipping_tier4_charge >= 0")


def downgrade() -> None:
    """Revert shipping tier columns, product/order_item shop links, and shops table."""
    with op.batch_alter_table("store_settings") as batch_op:
        for ck in (
            "ck_store_settings_t4_chg_nonneg",
            "ck_store_settings_t4_min_nonneg",
            "ck_store_settings_t3_chg_nonneg",
            "ck_store_settings_t3_max_nonneg",
            "ck_store_settings_t3_min_nonneg",
            "ck_store_settings_t2_chg_nonneg",
            "ck_store_settings_t2_max_nonneg",
            "ck_store_settings_t2_min_nonneg",
            "ck_store_settings_t1_chg_nonneg",
            "ck_store_settings_t1_max_nonneg",
            "ck_store_settings_t1_min_nonneg",
        ):
            batch_op.drop_constraint(ck, type_="check")
        for col in (
            "shipping_tier4_charge",
            "shipping_tier4_min",
            "shipping_tier3_charge",
            "shipping_tier3_max",
            "shipping_tier3_min",
            "shipping_tier2_charge",
            "shipping_tier2_max",
            "shipping_tier2_min",
            "shipping_tier1_charge",
            "shipping_tier1_max",
            "shipping_tier1_min",
        ):
            batch_op.drop_column(col)

    with op.batch_alter_table("order_items") as batch_op:
        batch_op.drop_constraint("fk_order_items_shop_id_shops", type_="foreignkey")
        batch_op.drop_index("ix_order_items_shop_id")
        batch_op.drop_column("shop_name")
        batch_op.drop_column("shop_id")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_constraint("fk_products_shop_id_shops", type_="foreignkey")
        batch_op.drop_index("ix_products_shop_id")
        batch_op.drop_column("shop_id")

    op.drop_index("ix_shops_category_active", table_name="shops")
    op.drop_index("ix_shops_is_deleted", table_name="shops")
    op.drop_index("ix_shops_is_active", table_name="shops")
    op.drop_index("ix_shops_category_id", table_name="shops")
    op.drop_index("ix_shops_slug", table_name="shops")
    op.drop_index("ix_shops_name", table_name="shops")
    op.drop_index("ix_shops_id", table_name="shops")
    op.drop_table("shops")
