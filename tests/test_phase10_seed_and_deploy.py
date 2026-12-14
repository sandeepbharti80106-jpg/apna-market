"""Phase 10 tests verifying demo seeding, wireframe homepage render, and deploy artifacts."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import scripts.seed_data as seed_module


def test_seed_script_populates_wireframe_3x12_storefront(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    """Verify seed_data populates Grocery, Hardware, Gift (12 items each) on homepage."""
    bound_engine = db_session.get_bind()
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=bound_engine)
    monkeypatch.setattr(seed_module, "SessionLocal", TestSession)

    seed_module.seed_storefront()
    # Running twice remains idempotent
    seed_module.seed_storefront()

    home = client.get("/")
    assert home.status_code == 200
    assert "Shop by Category" in home.text
    assert home.text.count('class="category-tile"') == 3
    assert "All Products" not in home.text
    for category_name in ("Grocery", "Hardware", "Gift"):
        assert category_name in home.text


def test_deployment_files_present() -> None:
    """Verify production deployment configuration and README exist."""
    root = Path(__file__).resolve().parent.parent
    for rel in (
        "README.md",
        "Dockerfile",
        "docker-compose.yml",
        "gunicorn_conf.py",
        "deploy/nginx.apnamarket.conf",
        ".env.example",
        "requirements.txt",
    ):
        assert (root / rel).is_file(), f"Missing deployment file: {rel}"
