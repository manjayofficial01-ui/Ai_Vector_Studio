"""Tests for 2026 vectorization controls: output mode, brand palette, and geometry cleanup."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from app.engines.assurance import assure
from app.engines.geometry import (
    close_seams,
    merge_duplicates,
    normalize_viewbox,
    regroup,
    snap_to_axis,
)
from app.engines.palette import enforce_brand_palette, enforce_output_mode
from app.models.schemas import GenerationSettings

SAMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">'
    '<rect x="0" y="0" width="50" height="100" fill="#e63946"/>'
    '<rect x="50" y="0" width="50" height="100" fill="#1d3557"/>'
    "</svg>"
)


def test_enforce_output_mode_grayscale_and_monochrome() -> None:
    gray = enforce_output_mode(SAMPLE_SVG, "grayscale")
    assert gray.converted == 2
    assert gray.divergence is None
    root = ET.fromstring(gray.svg)
    fills = [el.get("fill") for el in root.iter() if el.tag.endswith("rect")]
    for fill in fills:
        assert fill is not None and fill.startswith("#") and len(fill) == 7
        assert fill[1:3] == fill[3:5] == fill[5:7]

    mono = enforce_output_mode(SAMPLE_SVG, "monochrome", threshold=0.3)
    assert mono.converted == 2
    mono_root = ET.fromstring(mono.svg)
    mono_fills = {el.get("fill") for el in mono_root.iter() if el.tag.endswith("rect")}
    assert mono_fills <= {"#000000", "#ffffff"}


def test_enforce_brand_palette_snap_tolerance_and_remap() -> None:
    # Close red (#e63946 -> #ff0000, dE ~36) snaps at tolerance 1.0; distant navy (#1d3557 -> #0000ff) waits for 2.0.
    moderate = enforce_brand_palette(SAMPLE_SVG, ["#ff0000", "#0000ff"], tolerance=1.0)
    assert moderate.snapped == 1
    assert moderate.unmatched == 1
    assert moderate.mean_delta_e > 0.0

    wide = enforce_brand_palette(SAMPLE_SVG, ["#ff0000", "#0000ff"], tolerance=2.0)
    assert wide.snapped == 2
    assert wide.unmatched == 0

    # Zero tolerance leaves non-exact colours unmatched.
    strict = enforce_brand_palette(SAMPLE_SVG, ["#ff0000", "#0000ff"], tolerance=0.0)
    assert strict.snapped == 0
    assert strict.unmatched == 2

    # Explicit remap works even without a target_palette.
    remapped = enforce_brand_palette(SAMPLE_SVG, [], tolerance=1.0, remap={"#e63946": "#00ff00"})
    assert remapped.remapped == 1
    assert "#00ff00" in remapped.svg


def test_geometry_passes_are_deterministic_and_idempotent() -> None:
    seams = close_seams(SAMPLE_SVG, stroke_px=0.5)
    assert seams.metrics["seams_closed"] == 2
    assert close_seams(seams.svg, stroke_px=0.5).metrics["seams_closed"] == 0

    wobbly = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        '<line x1="10" y1="20" x2="90" y2="20.5" stroke="#000"/>'
        '<path d="M 10 10 L 90 10.4 L 90 80" fill="none" stroke="#000"/>'
        '<rect x="0" y="0" width="10" height="10" fill="#111111"/>'
        '<rect x="0" y="0" width="10" height="10" fill="#111111"/>'
        "</svg>"
    )
    snapped = snap_to_axis(wobbly, angle_deg=2.0)
    assert snapped.metrics["snapped_segments"] == 2
    assert snap_to_axis(snapped.svg, angle_deg=2.0).metrics["snapped_segments"] == 0

    dedup = merge_duplicates(snapped.svg)
    assert dedup.metrics["duplicates_removed"] == 1
    assert merge_duplicates(dedup.svg).metrics["duplicates_removed"] == 0

    vb = normalize_viewbox(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0, 0, 100.0, 100.0">'
        '<rect x="0" y="0" width="10" height="10" fill="#111111"/>'
        "</svg>"
    )
    assert vb.metrics["viewbox_normalized"] is True
    assert 'viewBox="0 0 100 100"' in vb.svg
    assert normalize_viewbox(vb.svg).metrics["viewbox_normalized"] is False


def test_regroup_by_color_and_assure_end_to_end() -> None:
    flat = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">'
        '<rect x="0" y="0" width="20" height="20" fill="#ff0000"/>'
        '<rect x="20" y="0" width="20" height="20" fill="#ff0000"/>'
        '<circle cx="60" cy="60" r="10" fill="#0000ff"/>'
        "</svg>"
    )
    grouped = regroup(flat, mode="color")
    assert grouped.metrics["groups_created"] == 1
    assert regroup(grouped.svg, mode="color").metrics["groups_created"] == 0

    settings = GenerationSettings(
        output_mode="grayscale",
        snap_to_axis=True,
        group_by="color",
        seam_fill=True,
    )
    outcome = assure(flat, settings)
    assert outcome.certificate.output is not None
    assert outcome.certificate.output.mode == "grayscale"
    assert outcome.certificate.output.converted > 0
