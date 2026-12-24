"""Application configuration loaded from environment variables."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Central configuration for Apna Market backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "Apna Market"
    APP_ENV: str = "development"
    DEBUG: bool = True
    BASE_URL: str = "http://127.0.0.1:8000"

    # Security & Auth
    SECRET_KEY: str = Field(default="dev-only-insecure-secret-key-change-in-env")
    CSRF_SECRET_KEY: str = Field(default="dev-only-insecure-csrf-key-change-in-env")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ADMIN_TOKEN_EXPIRE_MINUTES: int = 120
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://127.0.0.1:8000", "http://localhost:8000"]
    )

    # Database (PostgreSQL is the default)
    DATABASE_URL: str = ""
    DB_DRIVER: str = "postgresql+psycopg"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "apna_market"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_ECHO: bool = False

    # Razorpay Payment Gateway
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # Email / SMTP
    EMAIL_BACKEND: str = "console"
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@apnamarket.com"
    SMTP_FROM_NAME: str = "Apna Market"
    SMTP_USE_TLS: bool = True

    # File Uploads & Cloudinary Storage
    UPLOAD_DIR: str = "uploads"
    BACKUP_DIR: str = "backups"
    MAX_UPLOAD_SIZE_MB: int = 5
    ALLOWED_IMAGE_TYPES: list[str] = Field(
        default_factory=lambda: ["image/jpeg", "image/png", "image/webp"]
    )
    IMAGE_STORAGE_BACKEND: str = "auto"  # auto | cloudinary | local
    CLOUDINARY_URL: str = ""
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""
    CLOUDINARY_FOLDER: str = "apna-market"

    # Storefront & Order Business Rules
    FREE_SHIPPING_THRESHOLD: Decimal = Decimal("499.00")
    DEFAULT_SHIPPING_CHARGE: Decimal = Decimal("0.00")
    LOW_STOCK_THRESHOLD: int = 10
    OTP_EXPIRE_MINUTES: int = 10
    REQUIRE_DELIVERY_OTP: bool = True
    DELIVERY_OTP_EXPIRE_HOURS: int = 48

    # Mobile SMS Notification Gateway (set SMS_BACKEND=webhook in production)
    SMS_BACKEND: str = "console"
    SMS_WEBHOOK_URL: str = ""
    SMS_API_KEY: str = ""

    # Optional External AI / LLM API (server-side only; falls back cleanly to rule engine)
    AI_PROVIDER: str = ""  # "", "openai_compatible", "gemini"
    AI_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o-mini"
    AI_BASE_URL: str = ""
    AI_TIMEOUT_SECONDS: int = 12

    # Admin Bootstrap (CLI-only, never exposed publicly)
    BOOTSTRAP_ADMIN_NAME: str = "Apna Market Admin"
    BOOTSTRAP_ADMIN_EMAIL: str = ""
    BOOTSTRAP_ADMIN_PASSWORD: str = ""

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://127.0.0.1:8000", "http://localhost:8000"]

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            insecure_defaults = {
                "dev-only-insecure-secret-key-change-in-env",
                "dev-only-insecure-csrf-key-change-in-env",
                "replace-with-secure-random-secret-key-min-32-chars",
                "replace-with-secure-random-csrf-key-min-32-chars",
            }
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY in insecure_defaults:
                raise ValueError(
                    "SECRET_KEY must be set to a secure 32+ char value in production."
                )
            if len(self.CSRF_SECRET_KEY) < 32 or self.CSRF_SECRET_KEY in insecure_defaults:
                raise ValueError(
                    "CSRF_SECRET_KEY must be set to a secure 32+ char value in production."
                )
        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return a SQLAlchemy-compatible database URL defaulting to PostgreSQL."""
        raw_url = self.DATABASE_URL.strip()
        if not raw_url:
            raw_url = (
                f"{self.DB_DRIVER}://{self.DB_USER}:{self.DB_PASSWORD}"
                f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            )
        if raw_url.startswith("postgres://"):
            return "postgresql+psycopg://" + raw_url[len("postgres://") :]
        if raw_url.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw_url[len("postgresql://") :]
        return raw_url

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    @property
    def backup_path(self) -> Path:
        path = Path(self.BACKUP_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        return path

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def is_cloudinary_configured(self) -> bool:
        def _has_value(val: str) -> bool:
            cleaned = (val or "").strip()
            if not cleaned:
                return False
            lowered = cleaned.lower()
            return not (
                lowered.startswith("your_")
                or lowered.startswith("your-")
                or lowered in {"changeme", "replace_me", "placeholder"}
            )

        if _has_value(self.CLOUDINARY_URL) and self.CLOUDINARY_URL.strip().startswith(
            "cloudinary://"
        ):
            return True
        return all(
            _has_value(value)
            for value in (
                self.CLOUDINARY_CLOUD_NAME,
                self.CLOUDINARY_API_KEY,
                self.CLOUDINARY_API_SECRET,
            )
        )

    @property
    def is_ai_configured(self) -> bool:
        key = (self.AI_API_KEY or "").strip()
        if not key:
            return False
        lowered = key.lower()
        return not (
            lowered.startswith("replace")
            or lowered.startswith("your_")
            or lowered in {"changeme", "placeholder", "none"}
        )

    @property
    def resolved_image_storage_backend(self) -> str:
        mode = (self.IMAGE_STORAGE_BACKEND or "auto").strip().lower()
        if mode in {"cloudinary", "local"}:
            return mode
        return "cloudinary" if self.is_cloudinary_configured else "local"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
