"""Shared Pytest fixtures for Apna Market tests."""

from collections.abc import Generator
from pathlib import Path
import re

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import Base, build_engine, get_db
import app.models  # noqa: F401
from app.main import app as fastapi_app
from app.services.auth_service import create_initial_admin
from app.utils.email import email_outbox
from app.utils.rate_limit import rate_limiter
from app.utils.sms import sms_outbox


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide a clean isolated database session for each test."""
    db_file = tmp_path / "test_apna_market.db"
    test_engine = build_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, expire_on_commit=False, bind=test_engine
    )

    def _override_get_db() -> Generator[Session, None, None]:
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    prev_image_backend = settings.IMAGE_STORAGE_BACKEND
    settings.IMAGE_STORAGE_BACKEND = "local"
    rate_limiter.clear()
    rate_limiter.enabled = False
    email_outbox.clear()
    sms_outbox.clear()

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        fastapi_app.dependency_overrides.clear()
        settings.IMAGE_STORAGE_BACKEND = prev_image_backend
        rate_limiter.clear()
        rate_limiter.enabled = True
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> TestClient:
    """FastAPI TestClient backed by the isolated test database."""
    return TestClient(fastapi_app)


@pytest.fixture()
def admin_account(db_session: Session):
    """Create a test administrator directly via protected bootstrap service."""
    return create_initial_admin(
        db_session,
        full_name="Test Owner",
        email="admin@apnamarket.com",
        password="AdminStrongPassword123!",
    )


def extract_last_otp(to_email: str) -> str:
    """Read the latest 6-digit OTP sent to the given email from the dev outbox."""
    for record in reversed(email_outbox.messages):
        if record.to_email.lower() == to_email.lower():
            match = re.search(r"\b(\d{6})\b", record.text_body)
            if match:
                return match.group(1)
    raise AssertionError(f"No 6-digit OTP email found for {to_email}")
