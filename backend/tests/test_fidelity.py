"""Visual fidelity diagnostics: aspect-correct, multi-scale comparison."""

from __future__ import annotations

import base64
import io

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.core.errors import ValidationError
from app.engines.fidelity import compare

EXPECTED_KEYS = {
    "ssim",
    "colorSimilarity",
    "edgeSimilarity",
    "pixelMae",
    "pixelRmse",
    "ssimMultiScale",
    "ssimFine",
    "ssimCoarse",
    "edgeDensityDelta",
    "aspectRatioDelta",
}


def data_url(image: Image.Image) -> str:
    """Serialize a Pillow image as a PNG data URL."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def pattern(width: int, height: int) -> Image.Image:
    """A deterministic colourful pattern drawn proportionally at any size."""
    image = Image.new("RGB", (width, height), (18, 24, 48))
    draw = ImageDraw.Draw(image)
    for x in range(width):
        t = x / max(width - 1, 1)
        draw.line(
            [(x, 0), (x, height - 1)],
            fill=(int(30 + 210 * t), int(40 + 150 * (1 - t)), int(180 - 140 * t)),
        )
    draw.ellipse(
        [width * 0.15, height * 0.2, width * 0.55, height * 0.8],
        fill=(240, 200, 60),
        outline=(10, 10, 10),
        width=max(1, width // 64),
    )
    draw.rectangle(
        [width * 0.6, height * 0.15, width * 0.9, height * 0.55],
        fill=(200, 40, 90),
    )
    return image


def blocks(width: int, height: int) -> Image.Image:
    """A high-contrast pattern with strong edges (blur/inversion tests)."""
    image = Image.new("RGB", (width, height), (245, 245, 245))
    draw = ImageDraw.Draw(image)
    band = width / 8
    for index in range(0, 8, 2):
        draw.rectangle([index * band, 0, (index + 1) * band, height], fill=(15, 15, 15))
    draw.ellipse([width * 0.3, height * 0.25, width * 0.7, height * 0.75], fill=(230, 60, 30))
    return image


def test_identical_images_are_a_perfect_match() -> None:
    url = data_url(blocks(128, 128))
    metrics = compare(url, url)

    assert metrics["ssim"] == pytest.approx(1.0, abs=1e-6)
    assert metrics["ssimFine"] == pytest.approx(1.0, abs=1e-6)
    assert metrics["ssimCoarse"] == pytest.approx(1.0, abs=1e-6)
    assert metrics["edgeDensityDelta"] == pytest.approx(0.0, abs=1e-6)
    assert metrics["aspectRatioDelta"] == 0.0
    assert metrics["pixelMae"] == 0.0


def test_aspect_ratio_delta_exposes_a_shape_mismatch() -> None:
    """A 200x100 vs 100x100 pair must report a non-zero aspect delta."""
    wide = data_url(pattern(200, 100))
    square = data_url(pattern(100, 100))
    metrics = compare(wide, square)

    assert metrics["aspectRatioDelta"] > 0.0
    assert metrics["aspectRatioDelta"] == pytest.approx(1.0, abs=1e-6)
    # The two letterboxed frames no longer line up, so SSIM drops below 1.
    assert metrics["ssim"] < 1.0


def test_blurred_version_scores_lower_and_raises_edge_density_delta() -> None:
    sharp = blocks(128, 128)
    blurred = sharp.filter(ImageFilter.GaussianBlur(radius=6))
    baseline = compare(data_url(sharp), data_url(sharp))
    metrics = compare(data_url(sharp), data_url(blurred))

    assert metrics["ssim"] < 1.0
    assert metrics["ssim"] < baseline["ssim"]
    assert metrics["edgeDensityDelta"] > 0.0


def test_inverted_version_is_clearly_dissimilar() -> None:
    original = blocks(128, 128)
    inverted = ImageOps.invert(original)
    metrics = compare(data_url(original), data_url(inverted))

    assert metrics["ssim"] < 0.9
    assert metrics["ssim"] < 1.0


def test_all_metric_keys_are_present_and_well_formed() -> None:
    url = data_url(pattern(120, 90))
    metrics = compare(url, url)

    assert EXPECTED_KEYS <= set(metrics)
    for key, value in metrics.items():
        assert isinstance(value, float), f"{key} is not a float"
        assert value == round(value, 4), f"{key} is not rounded to 4 decimals"

    assert 0.0 <= metrics["ssim"] <= 1.0
    assert 0.0 <= metrics["ssimMultiScale"] <= 1.0
    assert 0.0 <= metrics["ssimFine"] <= 1.0
    assert 0.0 <= metrics["ssimCoarse"] <= 1.0
    assert 0.0 <= metrics["colorSimilarity"] <= 1.0
    assert 0.0 <= metrics["edgeSimilarity"] <= 1.0
    assert metrics["pixelMae"] >= 0.0
    assert metrics["pixelRmse"] >= 0.0
    assert metrics["edgeDensityDelta"] >= 0.0
    assert metrics["aspectRatioDelta"] >= 0.0
    # The primary key stays the multi-scale mean.
    assert metrics["ssim"] == metrics["ssimMultiScale"]


def test_same_aspect_ratio_at_different_resolutions_is_near_perfect() -> None:
    """Regression: equal shapes must not be distorted by the working size."""
    small = pattern(64, 32)
    large = small.resize((256, 128), Image.Resampling.LANCZOS)
    metrics = compare(data_url(small), data_url(large))

    assert metrics["aspectRatioDelta"] == 0.0
    assert metrics["ssim"] > 0.95
    assert metrics["pixelMae"] < 0.1


def test_invalid_input_raises_validation_error() -> None:
    valid = data_url(pattern(32, 32))

    with pytest.raises(ValidationError):
        compare("not-a-data-url", valid)
    with pytest.raises(ValidationError):
        compare(valid, "data:image/png;base64,AAAA")
