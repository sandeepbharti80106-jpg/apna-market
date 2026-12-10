"""Secure image validation, EXIF stripping, and storage using Pillow."""

from io import BytesIO
from pathlib import Path
import secrets

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

ALLOWED_PIL_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


async def validate_and_save_image(
    upload_file: UploadFile,
    *,
    subfolder: str,
    max_width: int = 1600,
    max_height: int = 1600,
) -> str:
    """Validate uploaded image bytes with Pillow, strip metadata, resize if huge, and save."""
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

            ext = ALLOWED_PIL_FORMATS[fmt]
            filename = f"{secrets.token_hex(12)}{ext}"
            target_dir = settings.upload_path / subfolder
            target_dir.mkdir(parents=True, exist_ok=True)
            target_path = target_dir / filename

            save_kwargs = {"optimize": True}
            if fmt in ("JPEG", "WEBP"):
                save_kwargs["quality"] = 88

            normalized.save(target_path, format=fmt, **save_kwargs)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    return f"/uploads/{subfolder}/{filename}"


def delete_local_upload(image_url: str | None) -> None:
    """Safely remove a file inside UPLOAD_DIR if it matches /uploads/..."""
    if not image_url or not image_url.startswith("/uploads/"):
        return
    rel = image_url[len("/uploads/") :]
    candidate = (settings.upload_path / rel).resolve()
    upload_root = settings.upload_path.resolve()
    if upload_root in candidate.parents and candidate.is_file():
        candidate.unlink(missing_ok=True)
