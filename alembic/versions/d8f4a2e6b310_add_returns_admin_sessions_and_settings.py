"""add_returns_admin_sessions_and_settings

Revision ID: d8f4a2e6b310
Revises: c7e3b9a4d210
Create Date: 2026-12-20 22:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8f4a2e6b310"
down_revision: Union[str, Sequence[str], None] = "c7e3b9a4d210"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add admin_sessions, product return policy, store settings toggles, and returns tables."""
    op.create_table(
        "admin_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("previous_refresh_hash", sa.String(length=128), nullable=True),
        sa.Column("previous_refresh_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=255), nullable=True),
        sa.Column("user_agent", sa.String(length=300), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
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
        sa.ForeignKeyConstraint(["admin_id"], ["admin_users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_sessions_id", "admin_sessions", ["id"], unique=False)
    op.create_index("ix_admin_sessions_admin_id", "admin_sessions", ["admin_id"], unique=False)
    op.create_index("ix_admin_sessions_session_id", "admin_sessions", ["session_id"], unique=True)
    op.create_index(
        "ix_admin_sessions_refresh_token_hash",
        "admin_sessions",
        ["refresh_token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_admin_sessions_previous_refresh_hash",
        "admin_sessions",
        ["previous_refresh_hash"],
        unique=False,
    )
    op.create_index("ix_admin_sessions_expires_at", "admin_sessions", ["expires_at"], unique=False)
    op.create_index(
        "ix_admin_sessions_admin_active",
        "admin_sessions",
        ["admin_id", "revoked_at"],
        unique=False,
    )

    with op.batch_alter_table("store_settings") as batch_op:
        batch_op.add_column(
            sa.Column(
                "shopkeeper_orders_enabled",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "return_window_days",
                sa.Integer(),
                server_default="7",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_store_settings_return_window_nonneg",
            "return_window_days >= 0",
        )

    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(
            sa.Column(
                "return_policy",
                sa.String(length=30),
                server_default="non_returnable",
                nullable=False,
            )
        )

    with op.batch_alter_table("order_items") as batch_op:
        batch_op.add_column(
            sa.Column(
                "return_policy_snapshot",
                sa.String(length=30),
                server_default="non_returnable",
                nullable=False,
            )
        )

    op.create_table(
        "return_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_number", sa.String(length=40), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("order_item_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("shop_id", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("evidence_images_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="requested", nullable=False),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("shopkeeper_notes", sa.Text(), nullable=True),
        sa.Column("pickup_scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_partner_note", sa.String(length=255), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("item_condition", sa.String(length=30), nullable=True),
        sa.Column("restocked", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("restocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("restocked_by_role", sa.String(length=30), nullable=True),
        sa.Column(
            "refund_amount",
            sa.Numeric(precision=12, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("refund_method", sa.String(length=30), nullable=True),
        sa.Column("refund_status", sa.String(length=30), server_default="pending", nullable=False),
        sa.Column("refund_reference", sa.String(length=150), nullable=True),
        sa.Column("refund_idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("refund_upi_or_bank_details", sa.String(length=300), nullable=True),
        sa.Column("refund_failure_reason", sa.String(length=300), nullable=True),
        sa.Column("refund_initiated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refund_processed_by_admin_id", sa.Integer(), nullable=True),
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
        sa.CheckConstraint("quantity > 0", name="ck_return_requests_qty_positive"),
        sa.CheckConstraint("refund_amount >= 0", name="ck_return_requests_refund_nonneg"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["shop_id"], ["shops.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["refund_processed_by_admin_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refund_idempotency_key"),
    )
    op.create_index("ix_return_requests_id", "return_requests", ["id"], unique=False)
    op.create_index(
        "ix_return_requests_return_number", "return_requests", ["return_number"], unique=True
    )
    op.create_index("ix_return_requests_order_id", "return_requests", ["order_id"], unique=False)
    op.create_index(
        "ix_return_requests_order_item_id", "return_requests", ["order_item_id"], unique=False
    )
    op.create_index("ix_return_requests_user_id", "return_requests", ["user_id"], unique=False)
    op.create_index("ix_return_requests_product_id", "return_requests", ["product_id"], unique=False)
    op.create_index("ix_return_requests_shop_id", "return_requests", ["shop_id"], unique=False)
    op.create_index("ix_return_requests_status", "return_requests", ["status"], unique=False)
    op.create_index(
        "ix_return_requests_refund_status", "return_requests", ["refund_status"], unique=False
    )
    op.create_index(
        "ix_return_requests_user_status", "return_requests", ["user_id", "status"], unique=False
    )
    op.create_index(
        "ix_return_requests_shop_status", "return_requests", ["shop_id", "status"], unique=False
    )

    op.create_table(
        "return_status_histories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("return_request_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("actor_role", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(length=120), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["return_request_id"], ["return_requests.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_return_status_histories_id", "return_status_histories", ["id"], unique=False
    )
    op.create_index(
        "ix_return_status_histories_return_request_id",
        "return_status_histories",
        ["return_request_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop returns, return policy columns, store setting additions, and admin_sessions."""
    op.drop_index(
        "ix_return_status_histories_return_request_id", table_name="return_status_histories"
    )
    op.drop_index("ix_return_status_histories_id", table_name="return_status_histories")
    op.drop_table("return_status_histories")

    op.drop_index("ix_return_requests_shop_status", table_name="return_requests")
    op.drop_index("ix_return_requests_user_status", table_name="return_requests")
    op.drop_index("ix_return_requests_refund_status", table_name="return_requests")
    op.drop_index("ix_return_requests_status", table_name="return_requests")
    op.drop_index("ix_return_requests_shop_id", table_name="return_requests")
    op.drop_index("ix_return_requests_product_id", table_name="return_requests")
    op.drop_index("ix_return_requests_user_id", table_name="return_requests")
    op.drop_index("ix_return_requests_order_item_id", table_name="return_requests")
    op.drop_index("ix_return_requests_order_id", table_name="return_requests")
    op.drop_index("ix_return_requests_return_number", table_name="return_requests")
    op.drop_index("ix_return_requests_id", table_name="return_requests")
    op.drop_table("return_requests")

    with op.batch_alter_table("order_items") as batch_op:
        batch_op.drop_column("return_policy_snapshot")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_column("return_policy")

    with op.batch_alter_table("store_settings") as batch_op:
        batch_op.drop_constraint("ck_store_settings_return_window_nonneg", type_="check")
        batch_op.drop_column("return_window_days")
        batch_op.drop_column("shopkeeper_orders_enabled")

    op.drop_index("ix_admin_sessions_admin_active", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_expires_at", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_previous_refresh_hash", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_refresh_token_hash", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_session_id", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_admin_id", table_name="admin_sessions")
    op.drop_index("ix_admin_sessions_id", table_name="admin_sessions")
    op.drop_table("admin_sessions")
