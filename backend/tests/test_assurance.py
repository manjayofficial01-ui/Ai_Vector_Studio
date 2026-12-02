"""The deterministic pass between a model and a published artifact."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from app.engines.accessibility import ensure_accessibility
from app.engines.assurance import assure, attach_certificate
from app.engines.artifact import measure
from app.engines.provenance import (
    ALLOWED_PROVENANCE_KEYS,
    CERTIFICATE_ID,
    PROVENANCE_ID,
    build_provenance,
    read_metadata,
    settings_digest,
)
from app.engines.svg_security import parse_xml
from app.models.schemas import GenerationSettings

SOURCE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <rect width="100.456" height="100" fill="#000000"/>
  <rect x="0" y="0" width="20" height="20" fill="#ff0000"/>
  <rect x="30" y="0" width="20" height="20" fill="#00ff00"/>
  <rect x="60" y="0" width="20" height="20" fill="#0000ff"/>
  <rect x="0" y="30" width="20" height="20" fill="#ffff00"/>
  <rect x="30" y="30" width="20" height="20" fill="#00ffff"/>
</svg>"""


def test_accessibility_adds_only_missing_semantics() -> None:
    updated, changes = ensure_accessibility(SOURCE, "A diagram", "Measured artwork")
    root = parse_xml(updated)
    assert root.get("role") == "img"
    assert root[0].text == "A diagram"
    assert root[1].text == "Measured artwork"
    assert changes

    again, second = ensure_accessibility(updated, "A diagram", "Measured artwork")
    assert again == updated
    assert second == []


def test_assurance_runs_every_stage_and_measures_published_bytes(tmp_path: Path) -> None:
    reference = tmp_path / "reference.png"
    Image.new("RGB", (8, 8), (0, 0, 255)).save(reference)
    settings = GenerationSettings(
        color_mode="max",
        color_count=4,
        optimize_preset="balanced",
        accessible=True,
    )
    provenance = build_provenance(
        generation_id="gen-test",
        settings=settings.model_dump(mode="json"),
        provider={"id": "p-1", "type": "mock", "model_id": "mock-svg-v1"},
    )
    outcome = assure(
        SOURCE,
        settings,
        reference_path=str(reference),
        provenance=provenance,
        source_label="sample.png",
    )

    assert not outcome.warnings
    assert outcome.certificate.palette is not None
    assert outcome.certificate.palette.after_opaque <= 4
    assert outcome.certificate.optimization is not None
    assert outcome.certificate.optimization.before_nodes == outcome.certificate.optimization.after_nodes
    assert outcome.certificate.fidelity is not None
    assert outcome.certificate.colors.actual == measure(outcome.svg).colors.actual
    root = parse_xml(outcome.svg)
    assert root.get("role") == "img"
    assert any(child.text and "sample.png" in child.text for child in root)
    assert read_metadata(outcome.svg, PROVENANCE_ID)["generationId"] == "gen-test"


def test_provenance_is_allow_listed_and_digest_only() -> None:
    settings = {"mode": "auto", "api_key": "sk-secret"}
    record = build_provenance(
        generation_id="gen-1",
        settings=settings,
        provider={"id": "p", "type": "mock", "model_id": "m", "api_key": "sk-secret"},
    )
    assert set(record) <= ALLOWED_PROVENANCE_KEYS
    assert "sk-secret" not in json.dumps(record)
    assert record["settingsDigest"].startswith("sha256:")
    assert record["providerId"] == "p"
    assert settings_digest(settings) == settings_digest(dict(reversed(list(settings.items()))))


def test_certificate_palette_count_matches_measurement_with_transparent_stop() -> None:
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
      <defs><linearGradient id="g">
        <stop offset="0" stop-color="#ff0000"/>
        <stop offset="1" stop-color="#ff00ff" stop-opacity="0"/>
      </linearGradient></defs>
      <rect width="100" height="100" fill="#ffffff"/>
      <rect x="0" y="0" width="40" height="40" fill="#00ff00"/>
      <rect x="50" y="50" width="40" height="40" fill="#0000ff"/>
    </svg>"""
    outcome = assure(svg, GenerationSettings(color_mode="max", color_count=4))
    assert outcome.certificate.palette is not None
    assert outcome.certificate.palette.after_opaque == outcome.certificate.colors.opaque


def test_export_certificate_without_provenance() -> None:
    """A direct SVG export has no provenance block but must still certify its bytes."""
    certificate = measure(SOURCE)
    exported = attach_certificate(SOURCE, certificate)
    metadata = read_metadata(exported, CERTIFICATE_ID)
    assert metadata is not None
    assert metadata["size_bytes"] == len(exported.encode("utf-8"))
    assert certificate.size_bytes == len(exported.encode("utf-8"))
    assert read_metadata(exported, PROVENANCE_ID) is None


def test_export_certificate_is_embedded_and_measured_after_metadata() -> None:
    certificate = measure(SOURCE)
    exported = attach_certificate(SOURCE, certificate, {"schema": "vector-studio/provenance/1"})
    metadata = read_metadata(exported, CERTIFICATE_ID)
    assert metadata is not None
    assert metadata["schema"] == "vector-studio/artifact/1"
    assert metadata["geometry"]["nodes"] == certificate.geometry.nodes
    assert metadata["size_bytes"] == len(exported.encode("utf-8"))
    assert certificate.size_bytes == len(exported.encode("utf-8"))
    assert read_metadata(exported, PROVENANCE_ID)["schema"] == "vector-studio/provenance/1"
