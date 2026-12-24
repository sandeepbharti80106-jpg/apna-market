"""Secure image validation, EXIF stripping, and storage via Cloudinary or local disk."""

from io import BytesIO
import logging
from pathlib import Path
import secrets
from urllib.parse import unquote, urlparse

import cloudinary
import cloudinary.uploader
from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

logger = logging.getLogger(__name__)

ALLOWED_PIL_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
PRODUCT_PLACEHOLDER_URL = "/static/customer/images/product-placeholder.svg"
BANNER_PLACEHOLDER_URL = "/static/customer/images/banner-placeholder.svg"
SHOP_PLACEHOLDER_URL = "/static/customer/images/shop-placeholder.svg"


def _parse_cloudinary_credentials() -> tuple[str, str, str]:
    """Return (cloud_name, api_key, api_secret) from settings or raise 503."""
    cloud_name = (settings.CLOUDINARY_CLOUD_NAME or "").strip()
    api_key = (settings.CLOUDINARY_API_KEY or "").strip()
    api_secret = (settings.CLOUDINARY_API_SECRET or "").strip()

    if settings.is_cloudinary_configured and not (cloud_name and api_key and api_secret):
        raw_url = (settings.CLOUDINARY_URL or "").strip()
        if raw_url.startswith("cloudinary://"):
            parsed = urlparse(raw_url)
            cloud_name = parsed.hostname or ""
            api_key = unquote(parsed.username or "")
            api_secret = unquote(parsed.password or "")

    if not settings.is_cloudinary_configured or not (cloud_name and api_key and api_secret):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloudinary storage is enabled, but Cloudinary credentials are not configured.",
        )

    return cloud_name, api_key, api_secret


def _configure_cloudinary() -> None:
    """Configure the Cloudinary Python SDK cleanly from server settings."""
    cloud_name, api_key, api_secret = _parse_cloudinary_credentials()
    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def _upload_bytes_to_cloudinary(data: bytes, *, subfolder: str, filename: str) -> str:
    """Upload validated image bytes to Cloudinary and return its permanent HTTPS URL."""
    _configure_cloudinary()
    folder_root = (settings.CLOUDINARY_FOLDER or "apna-market").strip().strip("/") or "apna-market"
    folder = f"{folder_root}/{subfolder}"
    public_id = Path(filename).stem

    try:
        result = cloudinary.uploader.upload(
            BytesIO(data),
            folder=folder,
            public_id=public_id,
            resource_type="image",
            overwrite=True,
            unique_filename=False,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Cloudinary image upload failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to upload image to cloud storage.",
        ) from exc

    secure_url = (result or {}).get("secure_url") or (result or {}).get("url")
    if not secure_url or not isinstance(secure_url, str):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Cloud storage upload did not return an image URL.",
        )
    if secure_url.startswith("http://") and not secure_url.startswith(
        ("http://127.0.0.1", "http://localhost")
    ):
        secure_url = "https://" + secure_url[len("http://") :]
    return secure_url


def extract_cloudinary_public_id(image_url: str | None) -> str | None:
    """Extract the Cloudinary public_id from a res.cloudinary.com image URL."""
    if not image_url or "res.cloudinary.com" not in image_url:
        return None
    parsed = urlparse(image_url.strip())
    marker = "/upload/"
    if marker not in parsed.path:
        return None
    tail = parsed.path.split(marker, 1)[1].lstrip("/")
    if not tail:
        return None

    parts = [part for part in tail.split("/") if part]
    while parts:
        head = parts[0]
        if (head.startswith("v") and head[1:].isdigit()) or ("," in head and "_" in head):
            parts.pop(0)
            continue
        break
    if not parts:
        return None
    joined = "/".join(parts)
    if "." in parts[-1]:
        joined = joined.rsplit(".", 1)[0]
    return joined or None


def local_upload_exists(image_url: str | None) -> bool:
    """Check whether a /uploads/... path resolves to an existing file on disk."""
    if not image_url or not image_url.startswith("/uploads/"):
        return False
    rel = image_url[len("/uploads/") :]
    candidate = (settings.upload_path / rel).resolve()
    upload_root = settings.upload_path.resolve()
    return upload_root in candidate.parents and candidate.is_file()


def is_image_available(image_url: str | None) -> bool:
    """Return True for external/Cloudinary URLs, static assets, or existing local uploads."""
    if not image_url or not image_url.strip():
        return False
    cleaned = image_url.strip()
    if cleaned.startswith(("http://", "https://", "/static/")):
        return True
    if cleaned.startswith("/uploads/"):
        return local_upload_exists(cleaned)
    return True


def resolve_image_url(
    candidates: list[str | None],
    default_url: str = PRODUCT_PLACEHOLDER_URL,
) -> str:
    """Pick the first reachable image URL, falling back to first non-empty path or placeholder."""
    cleaned = [url.strip() for url in candidates if url and url.strip()]
    for url in cleaned:
        if is_image_available(url):
            return url
    if cleaned:
        return cleaned[0]
    return default_url


async def validate_and_save_image(
    upload_file: UploadFile,
    *,
    subfolder: str,
    max_width: int = 1600,
    max_height: int = 1600,
) -> str:
    """Validate uploaded image bytes with Pillow, strip metadata, and store in Cloudinary or disk."""
    if subfolder not in {
        "products",
        "categories",
        "banners",
        "shops",
        "returns",
        "brands",
        "launches",
        "warranty",
    }:
        raise ValueError("Invalid upload subfolder.")

    if upload_file.content_type:
        ct = upload_file.content_type.strip().lower().split(";", 1)[0]
        allowed_cts = {t.lower() for t in settings.ALLOWED_IMAGE_TYPES} | {"image/jpg"}
        if ct not in allowed_cts:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only JPEG, PNG, and WebP images are permitted.",
            )

    raw_bytes = await upload_file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )

    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_PIL_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unsupported image format. Use JPEG, PNG, or WebP.",
                )
            normalized = ImageOps.exif_transpose(img)
            if fmt == "JPEG" and normalized.mode not in ("RGB", "L"):
                normalized = normalized.convert("RGB")
            elif fmt in ("PNG", "WEBP") and normalized.mode == "P":
                normalized = normalized.convert("RGBA")

            normalized.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)

            ext = ALLOWED_PIL_FORMATS[fmt]
            filename = f"{secrets.token_hex(12)}{ext}"

            save_kwargs = {"optimize": True}
            if fmt in ("JPEG", "WEBP"):
                save_kwargs["quality"] = 88

            encoded_buffer = BytesIO()
            normalized.save(encoded_buffer, format=fmt, **save_kwargs)
            encoded_bytes = encoded_buffer.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    if settings.resolved_image_storage_backend == "cloudinary":
        return _upload_bytes_to_cloudinary(
            encoded_bytes,
            subfolder=subfolder,
            filename=filename,
        )

    target_dir = settings.upload_path / subfolder
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_bytes(encoded_bytes)
    return f"/uploads/{subfolder}/{filename}"


def delete_uploaded_image(image_url: str | None) -> None:
    """Safely remove an uploaded image from local UPLOAD_DIR or Cloudinary."""
    if not image_url:
        return
    if image_url.startswith("/uploads/"):
        rel = image_url[len("/uploads/") :]
        candidate = (settings.upload_path / rel).resolve()
        upload_root = settings.upload_path.resolve()
        if upload_root in candidate.parents and candidate.is_file():
            candidate.unlink(missing_ok=True)
        return

    if "res.cloudinary.com" in image_url and settings.is_cloudinary_configured:
        public_id = extract_cloudinary_public_id(image_url)
        if not public_id:
            return
        try:
            _configure_cloudinary()
            cloudinary.uploader.destroy(
                public_id,
                resource_type="image",
                invalidate=True,
            )
        except Exception as exc:
            logger.warning("Cloudinary image delete failed (%s)", type(exc).__name__)


delete_local_upload = delete_uploaded_image
