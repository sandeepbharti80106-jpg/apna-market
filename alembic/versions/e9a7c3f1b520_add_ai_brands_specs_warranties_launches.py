"""add_ai_brands_specs_warranties_launches

Revision ID: e9a7c3f1b520
Revises: d8f4a2e6b310
Create Date: 2026-12-24 19:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9a7c3f1b520"
down_revision: Union[str, Sequence[str], None] = "d8f4a2e6b310"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add AI brands, structured specs, FAQs, reviews, launches, warranties, newsletter & AI logs."""
    op.create_table(
        "brands",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("logo_url", sa.String(length=500), nullable=True),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("is_own_brand", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_brands_id", "brands", ["id"], unique=False)
    op.create_index("ix_brands_name", "brands", ["name"], unique=True)
    op.create_index("ix_brands_slug", "brands", ["slug"], unique=True)
    op.create_index("ix_brands_is_own_brand", "brands", ["is_own_brand"], unique=False)
    op.create_index("ix_brands_is_active", "brands", ["is_active"], unique=False)
    op.create_index("ix_brands_is_deleted", "brands", ["is_deleted"], unique=False)

    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("brand_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "product_origin",
                sa.String(length=20),
                server_default="third_party",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("product_type", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("ai_capabilities", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("use_cases", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("compatibility", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("connectivity", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("battery_details", sa.String(length=300), nullable=True))
        batch_op.add_column(
            sa.Column("warranty_months", sa.Integer(), server_default="12", nullable=False)
        )
        batch_op.add_column(sa.Column("shipping_details", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("video_url", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("manual_url", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("setup_guide", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("is_best_seller", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch_op.add_column(
            sa.Column("is_new_arrival", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch_op.add_column(sa.Column("seo_title", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("seo_description", sa.String(length=500), nullable=True))
        batch_op.create_check_constraint(
            "ck_products_warranty_nonneg", "warranty_months >= 0"
        )
        batch_op.create_index("ix_products_brand_id", ["brand_id"], unique=False)
        batch_op.create_index("ix_products_product_origin", ["product_origin"], unique=False)
        batch_op.create_index("ix_products_is_best_seller", ["is_best_seller"], unique=False)
        batch_op.create_index("ix_products_is_new_arrival", ["is_new_arrival"], unique=False)
        batch_op.create_index(
            "ix_products_brand_origin",
            ["brand_id", "product_origin", "is_active", "is_deleted"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_products_brand_id_brands",
            "brands",
            ["brand_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("support_tickets") as batch_op:
        batch_op.add_column(sa.Column("product_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_support_tickets_product_id", ["product_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_support_tickets_product_id_products",
            "products",
            ["product_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("store_settings") as batch_op:
        batch_op.add_column(
            sa.Column(
                "ai_assistant_enabled",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "ai_chatbot_enabled",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "ai_daily_limit_per_user",
                sa.Integer(),
                server_default="50",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_store_settings_ai_limit_pos", "ai_daily_limit_per_user >= 1"
        )

    op.create_table(
        "product_specifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("spec_group", sa.String(length=80), nullable=True),
        sa.Column("spec_key", sa.String(length=120), nullable=False),
        sa.Column("spec_value", sa.String(length=400), nullable=False),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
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
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_specifications_id", "product_specifications", ["id"], unique=False)
    op.create_index(
        "ix_product_specifications_product_id", "product_specifications", ["product_id"], unique=False
    )
    op.create_index(
        "ix_prod_specs_prod_order",
        "product_specifications",
        ["product_id", "display_order"],
        unique=False,
    )

    op.create_table(
        "product_faqs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("category_tag", sa.String(length=60), server_default="setup", nullable=False),
        sa.Column("question", sa.String(length=300), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("display_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_faqs_id", "product_faqs", ["id"], unique=False)
    op.create_index("ix_product_faqs_product_id", "product_faqs", ["product_id"], unique=False)
    op.create_index(
        "ix_prod_faqs_prod_active", "product_faqs", ["product_id", "is_active"], unique=False
    )

    op.create_table(
        "product_reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=True),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("is_verified_purchase", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("is_approved", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_product_reviews_rating_range"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "user_id", name="uq_product_reviews_product_user"),
    )
    op.create_index("ix_product_reviews_id", "product_reviews", ["id"], unique=False)
    op.create_index("ix_product_reviews_product_id", "product_reviews", ["product_id"], unique=False)
    op.create_index("ix_product_reviews_user_id", "product_reviews", ["user_id"], unique=False)
    op.create_index(
        "ix_prod_reviews_prod_approved", "product_reviews", ["product_id", "is_approved"], unique=False
    )

    op.create_table(
        "recently_viewed_products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "product_id", name="uq_recent_viewed_user_product"),
    )
    op.create_index(
        "ix_recently_viewed_products_id", "recently_viewed_products", ["id"], unique=False
    )
    op.create_index(
        "ix_recently_viewed_products_user_id", "recently_viewed_products", ["user_id"], unique=False
    )
    op.create_index(
        "ix_recently_viewed_products_product_id",
        "recently_viewed_products",
        ["product_id"],
        unique=False,
    )
    op.create_index(
        "ix_recent_viewed_user_time",
        "recently_viewed_products",
        ["user_id", "viewed_at"],
        unique=False,
    )

    op.create_table(
        "product_launches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=220), nullable=False),
        sa.Column("tagline", sa.String(length=300), nullable=True),
        sa.Column("concept_description", sa.Text(), nullable=True),
        sa.Column("ai_highlights", sa.Text(), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("brand_id", sa.Integer(), nullable=True),
        sa.Column("prototype_image_url", sa.String(length=500), nullable=True),
        sa.Column("launch_status", sa.String(length=30), server_default="coming_soon", nullable=False),
        sa.Column("expected_launch_date", sa.Date(), nullable=True),
        sa.Column("estimated_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("is_own_innovation", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("linked_product_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["linked_product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_launches_id", "product_launches", ["id"], unique=False)
    op.create_index("ix_product_launches_name", "product_launches", ["name"], unique=False)
    op.create_index("ix_product_launches_slug", "product_launches", ["slug"], unique=True)
    op.create_index(
        "ix_product_launches_category_id", "product_launches", ["category_id"], unique=False
    )
    op.create_index("ix_product_launches_brand_id", "product_launches", ["brand_id"], unique=False)
    op.create_index(
        "ix_product_launches_launch_status", "product_launches", ["launch_status"], unique=False
    )
    op.create_index(
        "ix_product_launches_is_own_innovation",
        "product_launches",
        ["is_own_innovation"],
        unique=False,
    )
    op.create_index("ix_product_launches_is_active", "product_launches", ["is_active"], unique=False)

    op.create_table(
        "launch_interests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("launch_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.String(length=400), nullable=True),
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
        sa.ForeignKeyConstraint(["launch_id"], ["product_launches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("launch_id", "email", name="uq_launch_interest_email"),
    )
    op.create_index("ix_launch_interests_id", "launch_interests", ["id"], unique=False)
    op.create_index("ix_launch_interests_launch_id", "launch_interests", ["launch_id"], unique=False)
    op.create_index("ix_launch_interests_user_id", "launch_interests", ["user_id"], unique=False)
    op.create_index("ix_launch_interests_email", "launch_interests", ["email"], unique=False)

    op.create_table(
        "product_registrations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("registration_number", sa.String(length=40), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("order_item_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("serial_number_hash", sa.String(length=128), nullable=False),
        sa.Column("serial_last4", sa.String(length=16), nullable=False),
        sa.Column("purchase_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("warranty_months", sa.Integer(), nullable=False),
        sa.Column("warranty_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "verification_status", sa.String(length=30), server_default="verified", nullable=False
        ),
        sa.Column("admin_note", sa.Text(), nullable=True),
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
        sa.CheckConstraint("warranty_months >= 0", name="ck_prod_reg_warranty_months_nonneg"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_registrations_id", "product_registrations", ["id"], unique=False)
    op.create_index(
        "ix_product_registrations_registration_number",
        "product_registrations",
        ["registration_number"],
        unique=True,
    )
    op.create_index(
        "ix_product_registrations_user_id", "product_registrations", ["user_id"], unique=False
    )
    op.create_index(
        "ix_product_registrations_order_id", "product_registrations", ["order_id"], unique=False
    )
    op.create_index(
        "ix_product_registrations_order_item_id",
        "product_registrations",
        ["order_item_id"],
        unique=False,
    )
    op.create_index(
        "ix_product_registrations_product_id",
        "product_registrations",
        ["product_id"],
        unique=False,
    )
    op.create_index(
        "ix_product_registrations_serial_number_hash",
        "product_registrations",
        ["serial_number_hash"],
        unique=True,
    )
    op.create_index(
        "ix_product_registrations_warranty_expires_at",
        "product_registrations",
        ["warranty_expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_product_registrations_verification_status",
        "product_registrations",
        ["verification_status"],
        unique=False,
    )
    op.create_index(
        "ix_prod_reg_user_product",
        "product_registrations",
        ["user_id", "product_id"],
        unique=False,
    )

    op.create_table(
        "warranty_claims",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("claim_number", sa.String(length=40), nullable=False),
        sa.Column("registration_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("issue_title", sa.String(length=200), nullable=False),
        sa.Column("issue_description", sa.Text(), nullable=False),
        sa.Column("evidence_images_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="submitted", nullable=False),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["registration_id"], ["product_registrations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_warranty_claims_id", "warranty_claims", ["id"], unique=False)
    op.create_index("ix_warranty_claims_claim_number", "warranty_claims", ["claim_number"], unique=True)
    op.create_index(
        "ix_warranty_claims_registration_id", "warranty_claims", ["registration_id"], unique=False
    )
    op.create_index("ix_warranty_claims_user_id", "warranty_claims", ["user_id"], unique=False)
    op.create_index("ix_warranty_claims_product_id", "warranty_claims", ["product_id"], unique=False)
    op.create_index("ix_warranty_claims_status", "warranty_claims", ["status"], unique=False)
    op.create_index(
        "ix_warranty_claims_user_status", "warranty_claims", ["user_id", "status"], unique=False
    )

    op.create_table(
        "newsletter_subscriptions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_newsletter_subscriptions_id", "newsletter_subscriptions", ["id"], unique=False
    )
    op.create_index(
        "ix_newsletter_subscriptions_email", "newsletter_subscriptions", ["email"], unique=True
    )
    op.create_index(
        "ix_newsletter_subscriptions_user_id", "newsletter_subscriptions", ["user_id"], unique=False
    )

    op.create_table(
        "ai_interaction_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("feature", sa.String(length=40), nullable=False),
        sa.Column("query_text", sa.String(length=400), nullable=False),
        sa.Column("used_llm", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="ok", nullable=False),
        sa.Column("error_message", sa.String(length=400), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_interaction_logs_id", "ai_interaction_logs", ["id"], unique=False)
    op.create_index(
        "ix_ai_interaction_logs_user_id", "ai_interaction_logs", ["user_id"], unique=False
    )
    op.create_index(
        "ix_ai_interaction_logs_feature", "ai_interaction_logs", ["feature"], unique=False
    )
    op.create_index(
        "ix_ai_logs_user_feature_time",
        "ai_interaction_logs",
        ["user_id", "feature", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop AI brands, specs, FAQs, reviews, launches, warranties, newsletter & AI logs."""
    op.drop_index("ix_ai_logs_user_feature_time", table_name="ai_interaction_logs")
    op.drop_index("ix_ai_interaction_logs_feature", table_name="ai_interaction_logs")
    op.drop_index("ix_ai_interaction_logs_user_id", table_name="ai_interaction_logs")
    op.drop_index("ix_ai_interaction_logs_id", table_name="ai_interaction_logs")
    op.drop_table("ai_interaction_logs")

    op.drop_index("ix_newsletter_subscriptions_user_id", table_name="newsletter_subscriptions")
    op.drop_index("ix_newsletter_subscriptions_email", table_name="newsletter_subscriptions")
    op.drop_index("ix_newsletter_subscriptions_id", table_name="newsletter_subscriptions")
    op.drop_table("newsletter_subscriptions")

    op.drop_index("ix_warranty_claims_user_status", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_status", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_product_id", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_user_id", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_registration_id", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_claim_number", table_name="warranty_claims")
    op.drop_index("ix_warranty_claims_id", table_name="warranty_claims")
    op.drop_table("warranty_claims")

    op.drop_index("ix_prod_reg_user_product", table_name="product_registrations")
    op.drop_index("ix_product_registrations_verification_status", table_name="product_registrations")
    op.drop_index("ix_product_registrations_warranty_expires_at", table_name="product_registrations")
    op.drop_index("ix_product_registrations_serial_number_hash", table_name="product_registrations")
    op.drop_index("ix_product_registrations_product_id", table_name="product_registrations")
    op.drop_index("ix_product_registrations_order_item_id", table_name="product_registrations")
    op.drop_index("ix_product_registrations_order_id", table_name="product_registrations")
    op.drop_index("ix_product_registrations_user_id", table_name="product_registrations")
    op.drop_index("ix_product_registrations_registration_number", table_name="product_registrations")
    op.drop_index("ix_product_registrations_id", table_name="product_registrations")
    op.drop_table("product_registrations")

    op.drop_index("ix_launch_interests_email", table_name="launch_interests")
    op.drop_index("ix_launch_interests_user_id", table_name="launch_interests")
    op.drop_index("ix_launch_interests_launch_id", table_name="launch_interests")
    op.drop_index("ix_launch_interests_id", table_name="launch_interests")
    op.drop_table("launch_interests")

    op.drop_index("ix_product_launches_is_active", table_name="product_launches")
    op.drop_index("ix_product_launches_is_own_innovation", table_name="product_launches")
    op.drop_index("ix_product_launches_launch_status", table_name="product_launches")
    op.drop_index("ix_product_launches_brand_id", table_name="product_launches")
    op.drop_index("ix_product_launches_category_id", table_name="product_launches")
    op.drop_index("ix_product_launches_slug", table_name="product_launches")
    op.drop_index("ix_product_launches_name", table_name="product_launches")
    op.drop_index("ix_product_launches_id", table_name="product_launches")
    op.drop_table("product_launches")

    op.drop_index("ix_recent_viewed_user_time", table_name="recently_viewed_products")
    op.drop_index("ix_recently_viewed_products_product_id", table_name="recently_viewed_products")
    op.drop_index("ix_recently_viewed_products_user_id", table_name="recently_viewed_products")
    op.drop_index("ix_recently_viewed_products_id", table_name="recently_viewed_products")
    op.drop_table("recently_viewed_products")

    op.drop_index("ix_prod_reviews_prod_approved", table_name="product_reviews")
    op.drop_index("ix_product_reviews_user_id", table_name="product_reviews")
    op.drop_index("ix_product_reviews_product_id", table_name="product_reviews")
    op.drop_index("ix_product_reviews_id", table_name="product_reviews")
    op.drop_table("product_reviews")

    op.drop_index("ix_prod_faqs_prod_active", table_name="product_faqs")
    op.drop_index("ix_product_faqs_product_id", table_name="product_faqs")
    op.drop_index("ix_product_faqs_id", table_name="product_faqs")
    op.drop_table("product_faqs")

    op.drop_index("ix_prod_specs_prod_order", table_name="product_specifications")
    op.drop_index("ix_product_specifications_product_id", table_name="product_specifications")
    op.drop_index("ix_product_specifications_id", table_name="product_specifications")
    op.drop_table("product_specifications")

    with op.batch_alter_table("store_settings") as batch_op:
        batch_op.drop_constraint("ck_store_settings_ai_limit_pos", type_="check")
        batch_op.drop_column("ai_daily_limit_per_user")
        batch_op.drop_column("ai_chatbot_enabled")
        batch_op.drop_column("ai_assistant_enabled")

    with op.batch_alter_table("support_tickets") as batch_op:
        batch_op.drop_constraint("fk_support_tickets_product_id_products", type_="foreignkey")
        batch_op.drop_index("ix_support_tickets_product_id")
        batch_op.drop_column("product_id")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_constraint("fk_products_brand_id_brands", type_="foreignkey")
        batch_op.drop_index("ix_products_brand_origin")
        batch_op.drop_index("ix_products_is_new_arrival")
        batch_op.drop_index("ix_products_is_best_seller")
        batch_op.drop_index("ix_products_product_origin")
        batch_op.drop_index("ix_products_brand_id")
        batch_op.drop_constraint("ck_products_warranty_nonneg", type_="check")
        batch_op.drop_column("seo_description")
        batch_op.drop_column("seo_title")
        batch_op.drop_column("is_new_arrival")
        batch_op.drop_column("is_best_seller")
        batch_op.drop_column("setup_guide")
        batch_op.drop_column("manual_url")
        batch_op.drop_column("video_url")
        batch_op.drop_column("shipping_details")
        batch_op.drop_column("warranty_months")
        batch_op.drop_column("battery_details")
        batch_op.drop_column("connectivity")
        batch_op.drop_column("compatibility")
        batch_op.drop_column("use_cases")
        batch_op.drop_column("ai_capabilities")
        batch_op.drop_column("product_type")
        batch_op.drop_column("product_origin")
        batch_op.drop_column("brand_id")

    op.drop_index("ix_brands_is_deleted", table_name="brands")
    op.drop_index("ix_brands_is_active", table_name="brands")
    op.drop_index("ix_brands_is_own_brand", table_name="brands")
    op.drop_index("ix_brands_slug", table_name="brands")
    op.drop_index("ix_brands_name", table_name="brands")
    op.drop_index("ix_brands_id", table_name="brands")
    op.drop_table("brands")
