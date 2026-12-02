"""Image ingestion engine: magic-byte validation, safe decode, original bytes preserved."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings
from app.core.errors import ValidationError

# (offset, signature, mime, canonical extension)
SIGNATURES: list[tuple[int, bytes, str, str]] = [
    (0, b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (0, b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (0, b"BM", "image/bmp", "bmp"),
    (0, b"II*\x00", "image/tiff", "tiff"),
    (0, b"MM\x00*", "image/tiff", "tiff"),
]


@dataclass
class IngestedImage:
    data: bytes
    filename: str
    mime: str
    extension: str
    width: int
    height: int
    format: str
    orientation_applied: bool

    @property
    def pixel_count(self) -> int:
        return self.width * self.height


def detect_signature(data: bytes) -> tuple[str, str]:
    """Validate by file signature, never by filename alone."""
    if len(data) < 12:
        raise ValidationError("File is too small to be a valid image")
    for offset, signature, mime, extension in SIGNATURES:
        if data[offset : offset + len(signature)] == signature:
            return mime, extension
    if data[0:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise ValidationError(
        "Unsupported file type. Use JPG, PNG, WebP, BMP or TIFF.",
        {"supported": ["image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff"]},
    )


def ingest_image(data: bytes, filename: str) -> IngestedImage:
    if not data:
        raise ValidationError("Empty upload")
    if len(data) > settings.max_upload_bytes:
        raise ValidationError(
            "File exceeds the configured size limit",
            {"bytes": len(data), "limit": settings.max_upload_bytes},
        )

    mime, extension = detect_signature(data)
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.verify()
        with Image.open(io.BytesIO(data)) as raw:
            original_size = raw.size
            oriented = ImageOps.exif_transpose(raw)
            image_format = (raw.format or extension).lower()
            oriented.load()
            width, height = oriented.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValidationError("Image is corrupt or cannot be decoded", {"detail": str(exc)[:200]}) from exc

    if width <= 0 or height <= 0:
        raise ValidationError("Image has invalid dimensions")
    if width * height > settings.max_pixels:
        raise ValidationError(
            "Decoded image exceeds the pixel limit (possible decompression bomb)",
            {"pixels": width * height, "limit": settings.max_pixels},
        )

    return IngestedImage(
        data=data,
        filename=filename,
        mime=mime,
        extension=extension,
        width=width,
        height=height,
        format=image_format,
        orientation_applied=oriented.size != original_size,
    )
