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

from PIL import Image, ImageOps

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


def preprocess_image(
    image: IngestedImage,
    image_id: str,
    profile_name: str = "reference",
    overrides: dict | None = None,
) -> PreprocessResult:
    profile = resolve_profile(profile_name, overrides)
    size = int(profile["size"])
    fit_aspect = bool(profile.get("fit_aspect", False))
    target = (size, size)

    with Image.open(io.BytesIO(image.data)) as raw:
        oriented = ImageOps.exif_transpose(raw)
        oriented.load()
        orig_w, orig_h = oriented.size
        source = _flatten_alpha(oriented) if profile["flatten_alpha"] else oriented.convert("RGBA")
        if fit_aspect:
            scale = min(1.0, size / max(1, max(orig_w, orig_h)))
            proc_w = max(1, round(orig_w * scale))
            proc_h = max(1, round(orig_h * scale))
            prepared = (
                source.resize((proc_w, proc_h), Image.Resampling.BICUBIC)
                if (proc_w, proc_h) != (orig_w, orig_h)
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
            scale = min(size / max(1, orig_w), size / max(1, orig_h))
            feature_w = max(1, round(orig_w * scale))
            feature_h = max(1, round(orig_h * scale))
            offset_x = (size - feature_w) // 2
            offset_y = (size - feature_h) // 2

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
        alpha_handling="flattened-on-white" if profile["flatten_alpha"] else "preserved",
        padding=list(profile["padding"]),
    )

    buffer = io.BytesIO()
    preview = prepared.copy()
    preview.thumbnail((512, 512))
    preview.save(buffer, format="PNG", optimize=True)
    data_url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    return PreprocessResult(path=path, metadata=metadata, preview_data_url=data_url)
