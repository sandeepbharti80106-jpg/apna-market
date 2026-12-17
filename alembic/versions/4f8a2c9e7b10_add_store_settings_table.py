"""add_store_settings_table

Revision ID: 4f8a2c9e7b10
Revises: 1913d5232cb1
Create Date: 2026-12-17 19:15:00.000000
"""

from decimal import Decimal
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4f8a2c9e7b10"
down_revision: Union[str, Sequence[str], None] = "1913d5232cb1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create persistent store_settings singleton table and seed defaults."""
    op.create_table(
        "store_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "minimum_order_amount",
            sa.Numeric(precision=12, scale=2),
            server_default="100.00",
            nullable=False,
        ),
        sa.Column(
            "online_payment_enabled",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="ck_store_settings_singleton"),
        sa.CheckConstraint(
            "minimum_order_amount >= 0",
            name="ck_store_settings_min_order_nonneg",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    store_settings_table = sa.table(
        "store_settings",
        sa.column("id", sa.Integer()),
        sa.column("minimum_order_amount", sa.Numeric(precision=12, scale=2)),
        sa.column("online_payment_enabled", sa.Boolean()),
    )
    op.bulk_insert(
        store_settings_table,
        [
            {
                "id": 1,
                "minimum_order_amount": Decimal("100.00"),
                "online_payment_enabled": True,
            }
        ],
    )


def downgrade() -> None:
    """Drop store_settings table."""
    op.drop_table("store_settings")
