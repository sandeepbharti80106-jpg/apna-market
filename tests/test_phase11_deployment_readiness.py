"""Phase 11 tests verifying Cloudinary storage, Neon DB SSL/pooling, non-interactive bootstrap, and Render config."""

from io import BytesIO
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, settings
from app.models.user import AdminUser
import scripts.bootstrap_admin as bootstrap_mod


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (64, 64), color=(234, 88, 12)).save(buf, format="PNG")
    return buf.getvalue()


def test_cloudinary_upload_and_local_fallback(
    client: TestClient, admin_account, tmp_path: Path, monkeypatch
) -> None:
    """Verify auto storage uses local in dev and Cloudinary when configured, with Pillow validation."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))

    # Default (no Cloudinary credentials) resolves to local
    assert settings.resolved_image_storage_backend == "local"

    login = client.post(
        "/api/admin/auth/login",
        json={"email": "admin@apnamarket.com", "password": "AdminStrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Enable Cloudinary credentials in settings
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "apna-demo-cloud")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "1234567890")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "super_secret_cloud_key")
    monkeypatch.setattr(settings, "IMAGE_STORAGE_BACKEND", "auto")
    assert settings.resolved_image_storage_backend == "cloudinary"

    uploaded_calls: list[dict] = []

    def fake_cloud_upload(file_obj, **kwargs):
        data = file_obj.read()
        assert len(data) > 0
        uploaded_calls.append(kwargs)
        return {
            "secure_url": f"https://res.cloudinary.com/apna-demo-cloud/image/upload/v1/{kwargs['folder']}/{kwargs['public_id']}.png"
        }

    monkeypatch.setattr("cloudinary.uploader.upload", fake_cloud_upload)

    # Reject invalid image bytes BEFORE reaching Cloudinary
    bad = client.post(
        "/api/admin/banners/upload-image",
        files={"file": ("bad.png", b"not-an-image", "image/png")},
        headers=headers,
    )
    assert bad.status_code == 400
    assert len(uploaded_calls) == 0

    # Valid image uploads to Cloudinary and never leaks API secret
    good = client.post(
        "/api/admin/banners/upload-image",
        files={"file": ("banner.png", _png_bytes(), "image/png")},
        headers=headers,
    )
    assert good.status_code == 200
    url = good.json()["image_url"]
    assert url.startswith("https://res.cloudinary.com/apna-demo-cloud/")
    assert "super_secret_cloud_key" not in good.text
    assert len(uploaded_calls) == 1


def test_neon_ssl_and_conservative_pool_defaults() -> None:
    """Verify conservative free-tier pool defaults and Neon PostgreSQL SSL URL normalization."""
    cfg_default = Settings(_env_file=None, DATABASE_URL="")
    assert cfg_default.DB_POOL_SIZE == 5
    assert cfg_default.DB_MAX_OVERFLOW == 5
    assert cfg_default.DB_POOL_RECYCLE == 300

    neon_cfg = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/apna_market",
    )
    assert neon_cfg.sqlalchemy_database_url == (
        "postgresql+psycopg://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/apna_market?sslmode=require"
    )

    explicit_ssl = Settings(
        _env_file=None,
        DATABASE_URL="postgres://user:pass@db.example.com:5432/apna_market",
        DB_SSL_MODE="require",
    )
    assert explicit_ssl.sqlalchemy_database_url == (
        "postgresql+psycopg://user:pass@db.example.com:5432/apna_market?sslmode=require"
    )


def test_non_interactive_admin_bootstrap(
    db_session: Session, monkeypatch, capsys
) -> None:
    """Verify non-interactive admin bootstrap creates super_admin safely without leaking password."""
    bound_engine = db_session.get_bind()
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=bound_engine)
    monkeypatch.setattr(bootstrap_mod, "SessionLocal", TestSession)

    # Skip cleanly when unset and --skip-if-unset is given
    monkeypatch.setattr(bootstrap_mod.settings, "BOOTSTRAP_ADMIN_EMAIL", "")
    monkeypatch.setattr(bootstrap_mod.settings, "BOOTSTRAP_ADMIN_PASSWORD", "")
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin.py", "--non-interactive", "--skip-if-unset"])
    assert bootstrap_mod.main() == 0

    # Fail when unset and --skip-if-unset is NOT given
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin.py", "--non-interactive"])
    assert bootstrap_mod.main() == 1

    # Succeed with valid env vars and never print password
    secret_pw = "SuperAdminSecret2026!"
    monkeypatch.setattr(bootstrap_mod.settings, "BOOTSTRAP_ADMIN_EMAIL", "render.owner@apnamarket.com")
    monkeypatch.setattr(bootstrap_mod.settings, "BOOTSTRAP_ADMIN_PASSWORD", secret_pw)
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin.py", "--non-interactive"])
    assert bootstrap_mod.main() == 0

    captured = capsys.readouterr()
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err

    created = (
        db_session.query(AdminUser)
        .filter(AdminUser.email == "render.owner@apnamarket.com")
        .first()
    )
    assert created is not None
    assert created.role == "super_admin"


def test_render_blueprint_and_python_version_files() -> None:
    """Verify render.yaml and .python-version exist with single-worker Render Free config."""
    root = Path(__file__).resolve().parent.parent
    render_yaml = (root / "render.yaml").read_text(encoding="utf-8")
    assert "app.main:app" in render_yaml
    assert "--workers 1" in render_yaml
    assert "alembic upgrade head" in render_yaml
    assert "healthCheckPath: /health" in render_yaml
    assert (root / ".python-version").read_text(encoding="utf-8").strip().startswith("3.13")
