"""Visual fidelity diagnostics.

Metrics are descriptive only. They do NOT establish semantic correctness or
an overall 'accuracy' score. Rasterization is performed by the browser, which
sends the rendered SVG back as PNG for comparison.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from app.core.errors import ValidationError


def _decode(data_url: str) -> Image.Image:
    if "," not in data_url or not data_url.startswith("data:"):
        raise ValidationError("Expected a data URL")
    payload = data_url.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload)
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise ValidationError("Could not decode comparison image") from exc


def _to_array(image: Image.Image, size: tuple[int, int]) -> np.ndarray:
    return np.asarray(image.resize(size, Image.Resampling.LANCZOS), dtype=np.float32) / 255.0


def _ssim(a: np.ndarray, b: np.ndarray) -> float:
    a_gray = a.mean(axis=2)
    b_gray = b.mean(axis=2)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = a_gray.mean(), b_gray.mean()
    sigma_a, sigma_b = a_gray.std(), b_gray.std()
    covariance = ((a_gray - mu_a) * (b_gray - mu_b)).mean()
    luminance = (2 * mu_a * mu_b + c1) / (mu_a**2 + mu_b**2 + c1)
    contrast = (2 * sigma_a * sigma_b + c2) / (sigma_a**2 + sigma_b**2 + c2)
    structure = (covariance + c2 / 2) / (sigma_a * sigma_b + c2 / 2)
    return float(max(0.0, min(1.0, luminance * contrast * structure)))


def compare(original_url: str, rendered_url: str) -> dict[str, Any]:
    original = _decode(original_url)
    rendered = _decode(rendered_url)
    size = (384, 384)
    a = _to_array(original, size)
    b = _to_array(rendered, size)

    diff = np.abs(a - b)
    mae = float(diff.mean())
    rmse = float(np.sqrt((diff**2).mean()))

    hist_a = np.zeros(768, dtype=np.float32)
    hist_b = np.zeros(768, dtype=np.float32)
    for channel in range(3):
        hist_a[channel * 256 : (channel + 1) * 256] = np.histogram(
            (a[:, :, channel] * 255).astype(np.uint8), bins=256, range=(0, 256)
        )[0]
        hist_b[channel * 256 : (channel + 1) * 256] = np.histogram(
            (b[:, :, channel] * 255).astype(np.uint8), bins=256, range=(0, 256)
        )[0]
    hist_a /= hist_a.sum() + 1e-8
    hist_b /= hist_b.sum() + 1e-8
    color_similarity = float(np.minimum(hist_a, hist_b).sum())

    edge_a = np.asarray(
        Image.fromarray((a * 255).astype(np.uint8)).convert("L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    edge_b = np.asarray(
        Image.fromarray((b * 255).astype(np.uint8)).convert("L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    edge_a = (edge_a - edge_a.mean()) / (edge_a.std() + 1e-8)
    edge_b = (edge_b - edge_b.mean()) / (edge_b.std() + 1e-8)
    edge_similarity = float(max(0.0, min(1.0, (edge_a * edge_b).mean())))

    return {
        "ssim": round(_ssim(a, b), 4),
        "colorSimilarity": round(color_similarity, 4),
        "edgeSimilarity": round(edge_similarity, 4),
        "pixelMae": round(mae, 4),
        "pixelRmse": round(rmse, 4),
    }
