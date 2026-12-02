"""Measurements must describe the document, not the request that produced it."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.engines.artifact import (
    delta_e,
    measure,
    parse_paint,
    reference_palette_distance,
)

SAMPLE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <defs><linearGradient id="grad">
    <stop offset="0" stop-color="#ff0000"/>
    <stop offset="1" stop-color="#0000ff" stop-opacity="0.5"/>
  </linearGradient></defs>
  <g fill="green">
    <path d="M0 0 L10 0 L10 10 Z"/>
    <circle cx="5" cy="5" r="2" fill="#ff0000" stroke="none"/>
    <rect x="0" y="0" width="10" height="10" fill="none" stroke="#000" stroke-width="0"/>
    <rect x="0" y="0" width="10" height="10" style="fill: rgba(0, 0, 255, 0.5); stroke: #fff"/>
  </g>
</svg>"""


def test_parse_paint_handles_svg_and_css_forms() -> None:
    assert parse_paint("#f00").rgba == (255, 0, 0, 255)
    assert parse_paint("#ff000080").rgba == (255, 0, 0, 128)
    assert parse_paint("rgb(0 128 255)").rgba == (0, 128, 255, 255)
    assert parse_paint("rgba(0, 0, 255, 0.5)").rgba == (0, 0, 255, 128)
    assert parse_paint("hsl(120, 100%, 50%)").rgba == (0, 255, 0, 255)
    assert parse_paint("navy").rgba == (0, 0, 128, 255)
    assert parse_paint("none").kind == "none"
    assert parse_paint("transparent").kind == "transparent"
    assert parse_paint("currentColor").kind == "current"
    assert parse_paint("url(#grad)").kind == "paint-server"
    assert parse_paint("not-a-colour").kind == "unresolvable"


def test_measure_counts_visible_paints_only() -> None:
    certificate = measure(SAMPLE)
    assert certificate.schema_version == "vector-studio/artifact/1"
    assert certificate.colors.opaque == 3  # green, red, white
    assert certificate.colors.translucent == 1  # one blue RGBA key
    palette = {entry["hex"]: entry["uses"] for entry in certificate.colors.palette}
    assert palette["#ff0000"] == 2  # circle fill + gradient stop
    assert palette["#008000"] == 1
    assert "#000000" not in palette  # stroke-width="0" paints nothing

    assert certificate.geometry.paths == 1
    assert certificate.geometry.nodes == 15  # 3 path nodes + circle(4) + 2 rects(4)
    assert certificate.geometry.groups == 1
    assert certificate.geometry.primitives == 3
    assert certificate.effects.gradients == 1
    assert certificate.effects.stops == 2
    assert certificate.vector.true_vector
    assert certificate.size_bytes == len(SAMPLE.encode("utf-8"))


def test_line_default_fill_is_not_a_phantom_colour() -> None:
    payload = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<line x1="0" y1="0" x2="10" y2="10" stroke="#ff0000" stroke-width="2"/></svg>'
    )
    certificate = measure(payload)
    assert certificate.colors.actual == 1
    assert certificate.colors.palette[0]["hex"] == "#ff0000"


def test_measure_detects_raster_and_embedded_data() -> None:
    payload = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">'
        '<image href="data:image/png;base64,AAA"/><rect width="1" height="1" fill="#fff"/></svg>'
    )
    certificate = measure(payload)
    assert not certificate.vector.true_vector
    assert certificate.vector.raster_images == 1
    assert certificate.vector.embedded_data >= 1


def test_delta_e_is_zero_for_identity_and_symmetric() -> None:
    assert delta_e((10, 20, 30), (10, 20, 30)) == 0
    assert delta_e((0, 0, 0), (255, 255, 255)) > 100
    assert delta_e((1, 2, 3), (9, 8, 7)) == delta_e((9, 8, 7), (1, 2, 3))


def test_reference_fidelity_is_frequency_weighted(tmp_path: Path) -> None:
    image = tmp_path / "reference.png"
    Image.new("RGB", (8, 8), (255, 0, 0)).save(image)
    report = reference_palette_distance(str(image), measure(SAMPLE))
    assert report.method == "palette-cie76"
    assert report.reference_colors >= 1
    assert report.palette_delta_e_mean >= 0
    assert "descriptive" in report.note
