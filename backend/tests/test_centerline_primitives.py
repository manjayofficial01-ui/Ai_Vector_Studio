"""Centreline, primitive and gradient regressions (review 4.6, 4.7, 4.9)."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from app.engines.centerline import trace_centerline
from app.engines.tracer import trace_image_to_svg
from app.models.schemas import GenerationSettings


def test_centerline_emits_stroke_only_cut_path(tmp_path):
    image = Image.new("RGB", (120, 80), "white")
    draw = ImageDraw.Draw(image)
    draw.line((10, 40, 110, 40), fill="black", width=4)
    path = tmp_path / "line.png"
    image.save(path)

    svg = trace_centerline(path, GenerationSettings(trace_mode="centerline", kerf_mm=0.2))
    assert 'data-cut="cut"' in svg
    assert 'fill="none"' in svg
    assert "data-kerf-mm=\"0.2\"" in svg


def test_outline_tracer_fits_a_circle_primitive(tmp_path):
    image = Image.new("RGB", (96, 96), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((16, 16, 80, 80), fill="#111111")
    path = tmp_path / "circle.png"
    image.save(path)

    svg = trace_image_to_svg(
        path, GenerationSettings(mode="precision", fit_primitives=True, fit_gradients=False)
    )
    assert "<circle" in svg or "<ellipse" in svg


def test_gradient_fit_replaces_flat_band_with_linear_gradient(tmp_path):
    width, height = 120, 120
    x = np.linspace(0, 1, width, dtype=np.float32)
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    rgb[:, :, 0] = (255 * (1 - x)).astype(np.uint8)
    rgb[:, :, 2] = (255 * x).astype(np.uint8)
    image = Image.fromarray(rgb, mode="RGB")
    path = tmp_path / "gradient.png"
    image.save(path)

    svg = trace_image_to_svg(
        path, GenerationSettings(mode="precision", fit_gradients=True, fit_primitives=False)
    )
    assert "linearGradient" in svg
