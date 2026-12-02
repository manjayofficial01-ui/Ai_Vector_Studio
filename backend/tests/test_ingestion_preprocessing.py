from __future__ import annotations

import pytest

from app.config import settings
from app.core.errors import ValidationError
from app.engines.ingestion import detect_signature, ingest_image
from app.engines.preprocessing import preprocess_image
from tests.conftest import png_bytes


def test_signature_detection() -> None:
    assert detect_signature(png_bytes()) == ("image/png", "png")
    with pytest.raises(ValidationError):
        detect_signature(b"not an image at all")


def test_corrupt_upload_rejected() -> None:
    data = b"\x89PNG\r\n\x1a\n" + b"garbage"
    with pytest.raises(ValidationError):
        ingest_image(data, "bad.png")


def test_oversize_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_upload_bytes", 32)
    with pytest.raises(ValidationError):
        ingest_image(png_bytes(), "big.png")


def test_reference_preprocess_centers_portrait_image() -> None:
    image = ingest_image(png_bytes(32, 64), "portrait.png")
    result = preprocess_image(image, "img-test", "reference")
    assert result.metadata.processed_width == 2048
    assert result.metadata.processed_height == 2048
    assert result.metadata.feature_height > result.metadata.feature_width
    assert result.metadata.offset_y < result.metadata.offset_x
    assert result.metadata.padding == [127, 127, 127]
    assert result.path.exists()


def test_alpha_is_flattened_in_reference_profile() -> None:
    image = ingest_image(png_bytes(24, 24, alpha=True), "alpha.png")
    result = preprocess_image(image, "img-alpha", "reference")
    assert result.metadata.alpha_handling == "flattened-on-white"
    from PIL import Image

    with Image.open(result.path) as rendered:
        assert rendered.mode == "RGB"
