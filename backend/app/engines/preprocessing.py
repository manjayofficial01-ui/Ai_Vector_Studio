"""Preprocessing engine with a reference-compatible profile and model-specific profiles.

Reference profile reproduces the published Unlimited-SVG recipe:
EXIF transpose -> alpha flattened onto white -> ImageOps.pad to 2048x2048
with bicubic resampling and RGB(127,127,127) padding, no tiling.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageOps

from app.config import settings
from app.core.errors import ValidationError
from app.engines.ingestion import IngestedImage
from app.models.schemas import TransformMetadata

PROFILES: dict[str, dict[str, object]] = {
    "aspect": {
        "size": 1536,
        "padding": (255, 255, 255),
        "flatten_alpha": True,
        "fit_aspect": True,
        "label": "Aspect fit ≤1536px / no pad",
    },
    "reference": {
        "size": 2048,
        "padding": (127, 127, 127),
        "flatten_alpha": True,
        "fit_aspect": False,
        "label": "Reference 2048² / gray pad",
    },
    "square": {
        "size": 1024,
        "padding": (255, 255, 255),
        "flatten_alpha": True,
        "fit_aspect": False,
        "label": "Square 1024² / white pad",
    },
    "preserve-alpha": {
        "size": 1536,
        "padding": (0, 0, 0, 0),
        "flatten_alpha": False,
        "fit_aspect": False,
        "label": "Alpha preserved 1536²",
    },
}


@dataclass
class PreprocessResult:
    path: Path
    metadata: TransformMetadata
    preview_data_url: str


def resolve_profile(name: str, overrides: dict | None = None) -> dict[str, object]:
    base = PROFILES.get(name)
    if base is None:
        raise ValidationError(f"Unknown preprocessing profile: {name}")
    profile = dict(base)
    if overrides:
        allowed = {"size", "padding", "flatten_alpha", "label"}
        profile.update({k: v for k, v in overrides.items() if k in allowed})
    size = int(profile["size"])
    if size < 64 or size > 4096:
        raise ValidationError("Preprocessing size must be between 64 and 4096")
    return profile


def _flatten_alpha(image: Image.Image) -> Image.Image:
    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in image.info:
        return image.convert("RGB")
    rgba = image.convert("RGBA")
    white = Image.new("RGB", rgba.size, (255, 255, 255))
    white.paste(rgba, mask=rgba.getchannel("A"))
    return white


def _auto_crop(image: Image.Image, padding: int = 4) -> Image.Image:
    rgb = image.convert("RGB")
    background = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
    difference = ImageChops.difference(rgb, background).convert("L")
    box = difference.point(lambda value: 255 if value > 12 else 0).getbbox()
    if box is None:
        return image
    left, top, right, bottom = box
    left, top = max(0, left - padding), max(0, top - padding)
    right, bottom = min(rgb.width, right + padding), min(rgb.height, bottom + padding)
    if right - left < 8 or bottom - top < 8:
        return image
    return image.crop((left, top, right, bottom))


def _deskew(image: Image.Image) -> Image.Image:
    """Pick the rotation that maximises row/column projection variance."""
    gray = image.convert("L")
    thumb = gray.copy()
    thumb.thumbnail((512, 512), Image.Resampling.BILINEAR)
    best_angle = 0.0
    best_score = -1.0
    for angle in [value / 2.0 for value in range(-16, 17)]:
        rotated = thumb.rotate(angle, resample=Image.Resampling.BILINEAR, expand=False, fillcolor=255)
        arr = np.asarray(rotated, dtype=np.float32)
        score = float(arr.sum(axis=0).var() + arr.sum(axis=1).var())
        if score > best_score:
            best_score, best_angle = score, angle
    if abs(best_angle) < 0.25:
        return image
    fill = (255, 255, 255, 0) if image.mode == "RGBA" else (255, 255, 255)
    return image.rotate(
        best_angle,
        resample=Image.Resampling.BICUBIC,
        expand=False,
        fillcolor=fill,
    )


def _remove_background(image: Image.Image, tolerance: float = 32.0) -> Image.Image:
    """Corner-colour chroma key with a soft edge; optional rembg is used when present."""
    try:
        from rembg import remove  # type: ignore

        return remove(image.convert("RGBA"))
    except Exception:
        pass
    rgba = image.convert("RGBA")
    arr = np.asarray(rgba).astype(np.float32)
    corners = np.array(
        [arr[0, 0, :3], arr[0, -1, :3], arr[-1, 0, :3], arr[-1, -1, :3]], dtype=np.float32
    )
    background = np.median(corners, axis=0)
    distance = np.sqrt(((arr[:, :, :3] - background) ** 2).sum(axis=2))
    alpha = np.clip((distance - tolerance) / max(1.0, tolerance * 0.75), 0.0, 1.0) * 255.0
    arr[:, :, 3] = np.minimum(arr[:, :, 3], alpha)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")


def _upscale(image: Image.Image, factor: int) -> Image.Image:
    factor = max(1, min(4, int(factor)))
    if factor == 1:
        return image
    width, height = image.size
    if max(width, height) * factor > settings.max_pixels**0.5:
        raise ValidationError("Upscaled image would exceed the pixel limit")
    return image.resize((width * factor, height * factor), Image.Resampling.LANCZOS)


def preprocess_image(
    image: IngestedImage,
    image_id: str,
    profile_name: str = "reference",
    overrides: dict | None = None,
    *,
    auto_crop: bool = False,
    deskew: bool = False,
    remove_background: bool = False,
    upscale: int = 1,
) -> PreprocessResult:
    profile = resolve_profile(profile_name, overrides)
    size = int(profile["size"])
    fit_aspect = bool(profile.get("fit_aspect", False))
    target = (size, size)

    operations: list[str] = []
    with Image.open(io.BytesIO(image.data)) as raw:
        oriented = ImageOps.exif_transpose(raw)
        oriented.load()
        orig_w, orig_h = oriented.size
        source = _flatten_alpha(oriented) if profile["flatten_alpha"] else oriented.convert("RGBA")
        if auto_crop:
            source = _auto_crop(source)
            operations.append("auto-crop")
        if deskew:
            source = _deskew(source)
            operations.append("deskew")
        if upscale > 1:
            source = _upscale(source, upscale)
            operations.append(f"upscale-{int(upscale)}x")
        source_w, source_h = source.size

        if fit_aspect:
            scale = min(1.0, size / max(1, max(source_w, source_h)))
            proc_w = max(1, round(source_w * scale))
            proc_h = max(1, round(source_h * scale))
            prepared = (
                source.resize((proc_w, proc_h), Image.Resampling.BICUBIC)
                if (proc_w, proc_h) != (source_w, source_h)
                else source.copy()
            )
            feature_w, feature_h = proc_w, proc_h
            offset_x, offset_y = 0, 0
        else:
            prepared = ImageOps.pad(
                source,
                target,
                method=Image.Resampling.BICUBIC,
                color=profile["padding"],
            )
            proc_w, proc_h = size, size
            scale = min(size / max(1, source_w), size / max(1, source_h))
            feature_w = max(1, round(source_w * scale))
            feature_h = max(1, round(source_h * scale))
            offset_x = (size - feature_w) // 2
            offset_y = (size - feature_h) // 2

        if remove_background:
            prepared = _remove_background(prepared)
            operations.append("remove-background")

    dest_dir = settings.images_dir / image_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / "processed.png"
    prepared.save(path, format="PNG", optimize=True)

    metadata = TransformMetadata(
        profile=str(profile["label"]),
        original_width=orig_w,
        original_height=orig_h,
        processed_width=proc_w,
        processed_height=proc_h,
        scale=round(scale, 6),
        offset_x=offset_x,
        offset_y=offset_y,
        feature_width=feature_w,
        feature_height=feature_h,
        orientation="exif-transpose" if image.orientation_applied else "none",
        alpha_handling=(
            "background-removed"
            if remove_background
            else "flattened-on-white" if profile["flatten_alpha"] else "preserved"
        ),
        padding=list(profile["padding"]),
        operations=operations,
    )

    buffer = io.BytesIO()
    preview = prepared.copy()
    preview.thumbnail((512, 512))
    preview.save(buffer, format="PNG", optimize=True)
    data_url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    return PreprocessResult(path=path, metadata=metadata, preview_data_url=data_url)
