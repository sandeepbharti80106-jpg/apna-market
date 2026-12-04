"""Phase 1 tests verifying project setup, config, database engine, and FastAPI app."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import build_engine, check_database_connection, get_db
from app.main import app


def test_default_database_is_postgresql() -> None:
    """Ensure Settings defaults to PostgreSQL when DATABASE_URL is unset."""
    cfg = Settings(_env_file=None, DATABASE_URL="")
    assert cfg.sqlalchemy_database_url.startswith("postgresql+psycopg://")
    assert "apna_market" in cfg.sqlalchemy_database_url


def test_database_url_normalizes_postgres_schemes() -> None:
    """Ensure postgres:// and postgresql:// URLs normalize to psycopg v3."""
    cfg1 = Settings(_env_file=None, DATABASE_URL="postgres://user:pass@host:5432/db")
    cfg2 = Settings(_env_file=None, DATABASE_URL="postgresql://user:pass@host:5432/db")
    assert cfg1.sqlalchemy_database_url == "postgresql+psycopg://user:pass@host:5432/db"
    assert cfg2.sqlalchemy_database_url == "postgresql+psycopg://user:pass@host:5432/db"


def test_sqlite_engine_health_check(tmp_path: Path) -> None:
    """Verify engine builder and SELECT 1 connectivity check."""
    db_file = tmp_path / "phase1_test.db"
    test_engine = build_engine(f"sqlite:///{db_file}")
    ok, dialect = check_database_connection(test_engine)
    assert ok is True
    assert dialect == "sqlite"
    test_engine.dispose()


def test_health_endpoint_and_security_headers(tmp_path: Path) -> None:
    """Verify FastAPI app boots, /health responds 200, and security headers exist."""
    test_engine = build_engine(f"sqlite:///{tmp_path / 'health.db'}")
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        response = client.get("/health")
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["app"] == "Apna Market"
        assert payload["database"]["connected"] is True
        assert payload["database"]["dialect"] == "sqlite"
        assert response.headers.get("x-content-type-options") == "nosniff"
        assert response.headers.get("x-frame-options") == "DENY"
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
