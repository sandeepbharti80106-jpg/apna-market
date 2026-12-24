"""SQLAlchemy models for structured specs, FAQs, reviews, launches, newsletter, recently viewed & AI logs."""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.utils.images import PRODUCT_PLACEHOLDER_URL, is_image_available

if TYPE_CHECKING:
    from app.models.brand import Brand
    from app.models.category import Category
    from app.models.product import Product
    from app.models.user import User

LAUNCH_STATUSES = ("concept", "prototype", "coming_soon", "launched")
AI_FEATURES = ("recommendation", "chatbot", "smart_search")


class ProductSpecification(Base, TimestampMixin):
    """Structured key-value technical specification entry for comparison & AI search."""

    __tablename__ = "product_specifications"
    __table_args__ = (
        Index("ix_prod_specs_prod_order", "product_id", "display_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    spec_group: Mapped[str | None] = mapped_column(String(80), nullable=True)
    spec_key: Mapped[str] = mapped_column(String(120), nullable=False)
    spec_value: Mapped[str] = mapped_column(String(400), nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    product: Mapped["Product"] = relationship("Product", back_populates="specifications")


class ProductFAQ(Base, TimestampMixin):
    """Knowledge base FAQ / troubleshooting Q&A optionally scoped to a specific product."""

    __tablename__ = "product_faqs"
    __table_args__ = (
        Index("ix_prod_faqs_prod_active", "product_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=True, index=True
    )
    category_tag: Mapped[str] = mapped_column(
        String(60), default="setup", server_default="setup", nullable=False
    )
    question: Mapped[str] = mapped_column(String(300), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)

    product: Mapped["Product | None"] = relationship("Product", back_populates="faqs")


class ProductReview(Base, TimestampMixin):
    """Genuine customer product review and rating tied to verified orders where applicable."""

    __tablename__ = "product_reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_product_reviews_rating_range"),
        UniqueConstraint("product_id", "user_id", name="uq_product_reviews_product_user"),
        Index("ix_prod_reviews_prod_approved", "product_id", "is_approved"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    is_verified_purchase: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    is_approved: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )

    product: Mapped["Product"] = relationship("Product", back_populates="reviews")
    user: Mapped["User"] = relationship("User")


class RecentlyViewedProduct(Base, TimestampMixin):
    """Real per-user recently viewed gadgets history feeding personalized recommendations."""

    __tablename__ = "recently_viewed_products"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_recent_viewed_user_product"),
        Index("ix_recent_viewed_user_time", "user_id", "viewed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped["User"] = relationship("User")
    product: Mapped["Product"] = relationship("Product")


class ProductLaunch(Base, TimestampMixin):
    """AI Innovation Lab upcoming gadget/concept with Notify Me interest tracking."""

    __tablename__ = "product_launches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True, nullable=False, index=True)
    tagline: Mapped[str | None] = mapped_column(String(300), nullable=True)
    concept_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_highlights: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    brand_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("brands.id", ondelete="SET NULL"), nullable=True, index=True
    )
    prototype_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    launch_status: Mapped[str] = mapped_column(
        String(30), default="coming_soon", server_default="coming_soon", nullable=False, index=True
    )
    expected_launch_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    estimated_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_own_innovation: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False, index=True
    )
    linked_product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False, index=True
    )

    category: Mapped["Category | None"] = relationship("Category")
    brand: Mapped["Brand | None"] = relationship("Brand", back_populates="launches")
    linked_product: Mapped["Product | None"] = relationship("Product")
    interests: Mapped[list["LaunchInterest"]] = relationship(
        "LaunchInterest",
        back_populates="launch",
        cascade="all, delete-orphan",
        order_by="LaunchInterest.created_at.desc()",
    )

    @property
    def display_image_url(self) -> str:
        if is_image_available(self.prototype_image_url):
            return self.prototype_image_url  # type: ignore[return-value]
        return PRODUCT_PLACEHOLDER_URL


class LaunchInterest(Base, TimestampMixin):
    """Customer Notify Me interest registration for an upcoming AI Innovation Lab item."""

    __tablename__ = "launch_interests"
    __table_args__ = (
        UniqueConstraint("launch_id", "email", name="uq_launch_interest_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    launch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("product_launches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)

    launch: Mapped["ProductLaunch"] = relationship("ProductLaunch", back_populates="interests")
    user: Mapped["User | None"] = relationship("User")


class NewsletterSubscription(Base, TimestampMixin):
    """Database-backed newsletter subscription records."""

    __tablename__ = "newsletter_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )

    user: Mapped["User | None"] = relationship("User")


class AIInteractionLog(Base, TimestampMixin):
    """Usage limit, fallback auditing, and error tracking for AI assistant/chatbot/search."""

    __tablename__ = "ai_interaction_logs"
    __table_args__ = (
        Index("ix_ai_logs_user_feature_time", "user_id", "feature", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    feature: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    query_text: Mapped[str] = mapped_column(String(400), nullable=False)
    used_llm: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), default="ok", server_default="ok", nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(400), nullable=True)

    user: Mapped["User | None"] = relationship("User")
