"""Secure image validation, EXIF stripping, and dual-mode storage (Local or Cloudinary)."""

from io import BytesIO
import logging
import re
import secrets
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader
from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

logger = logging.getLogger("apna_market.images")

ALLOWED_PIL_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def _configure_cloudinary() -> None:
    """Configure Cloudinary SDK from environment variables without exposing secrets."""
    if not settings.is_cloudinary_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloudinary storage selected, but credentials are not configured.",
        )
    raw_url = settings.CLOUDINARY_URL.strip()
    if raw_url and raw_url.startswith("cloudinary://"):
        parsed = urlparse(raw_url)
        cloudinary.config(
            cloud_name=parsed.hostname or settings.CLOUDINARY_CLOUD_NAME.strip(),
            api_key=parsed.username or settings.CLOUDINARY_API_KEY.strip(),
            api_secret=parsed.password or settings.CLOUDINARY_API_SECRET.strip(),
            secure=True,
        )
        return
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME.strip(),
        api_key=settings.CLOUDINARY_API_KEY.strip(),
        api_secret=settings.CLOUDINARY_API_SECRET.strip(),
        secure=True,
    )


def _upload_bytes_to_cloudinary(
    image_bytes: bytes,
    *,
    subfolder: str,
    public_id: str,
) -> str:
    """Upload sanitized image bytes to Cloudinary and return the HTTPS secure_url."""
    _configure_cloudinary()
    folder_prefix = settings.CLOUDINARY_FOLDER.strip().strip("/") or "apna-market"
    try:
        result = cloudinary.uploader.upload(
            BytesIO(image_bytes),
            folder=f"{folder_prefix}/{subfolder}",
            public_id=public_id,
            resource_type="image",
            overwrite=False,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Cloudinary upload failed for subfolder=%s", subfolder)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to upload image to cloud storage.",
        ) from exc

    secure_url = result.get("secure_url")
    if not secure_url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Cloud storage did not return an image URL.",
        )
    return str(secure_url)


async def validate_and_save_image(
    upload_file: UploadFile,
    *,
    subfolder: str,
    max_width: int = 1600,
    max_height: int = 1600,
) -> str:
    """Validate image with Pillow, strip EXIF, resize, and save locally or on Cloudinary."""
    if subfolder not in {"products", "categories", "banners"}:
        raise ValueError("Invalid upload subfolder.")

    if upload_file.content_type and upload_file.content_type not in settings.ALLOWED_IMAGE_TYPES:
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

            save_kwargs = {"optimize": True}
            if fmt in ("JPEG", "WEBP"):
                save_kwargs["quality"] = 88

            sanitized_buf = BytesIO()
            normalized.save(sanitized_buf, format=fmt, **save_kwargs)
            sanitized_bytes = sanitized_buf.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    stem = secrets.token_hex(12)
    if settings.resolved_image_storage_backend == "cloudinary":
        return _upload_bytes_to_cloudinary(
            sanitized_bytes, subfolder=subfolder, public_id=stem
        )

    ext = ALLOWED_PIL_FORMATS[fmt]
    filename = f"{stem}{ext}"
    target_dir = settings.upload_path / subfolder
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_bytes(sanitized_bytes)
    return f"/uploads/{subfolder}/{filename}"


def _extract_cloudinary_public_id(image_url: str) -> str | None:
    match = re.search(r"/upload/(?:v\d+/)?(.+?)\.[a-zA-Z0-9]+$", image_url)
    return match.group(1) if match else None


def delete_local_upload(image_url: str | None) -> None:
    """Safely remove a stored image from local UPLOAD_DIR or Cloudinary if applicable."""
    if not image_url:
        return

    if image_url.startswith("/uploads/"):
        rel = image_url[len("/uploads/") :]
        candidate = (settings.upload_path / rel).resolve()
        upload_root = settings.upload_path.resolve()
        if upload_root in candidate.parents and candidate.is_file():
            candidate.unlink(missing_ok=True)
        return

    if "res.cloudinary.com/" in image_url and settings.is_cloudinary_configured:
        public_id = _extract_cloudinary_public_id(image_url)
        if public_id:
            try:
                _configure_cloudinary()
                cloudinary.uploader.destroy(public_id, resource_type="image")
            except Exception:
                logger.warning("Failed to delete remote Cloudinary asset.")
