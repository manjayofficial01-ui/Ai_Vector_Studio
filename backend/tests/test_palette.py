"""Palette enforcement is a guarantee, not a prompt suggestion."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from app.engines.artifact import measure
from app.engines.palette import enforce_palette
from app.engines.svg_security import localname

SIX_COLOURS = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <rect width="100" height="100" fill="#000000"/>
  <path d="M0 0 L20 0 L20 20 Z" fill="#ff0000"/>
  <rect x="30" y="0" width="20" height="20" fill="#00ff00"/>
  <rect x="60" y="0" width="20" height="20" fill="#0000ff"/>
  <rect x="0" y="30" width="20" height="20" fill="#ffff00"/>
  <rect x="30" y="30" width="20" height="20" fill="#00ffff"/>
</svg>"""

TRANSLUCENT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <rect width="100" height="100" fill="#ff0000"/>
  <rect x="0" y="0" width="40" height="40" fill="#ff000080"/>
  <rect x="50" y="0" width="40" height="40" fill="#00ff00"/>
  <rect x="0" y="50" width="40" height="40" fill="#0000ff"/>
  <rect x="50" y="50" width="40" height="40" fill="#ffff00"/>
</svg>"""


def _paths(svg: str) -> list[str]:
    return [element.get("d", "") for element in ET.fromstring(svg).iter() if localname(element.tag) == "path"]


def test_enforcement_reduces_palette_without_touching_geometry() -> None:
    before = measure(SIX_COLOURS)
    result = enforce_palette(SIX_COLOURS, 4, "max")
    after = measure(result.svg)

    assert result.before_opaque == 6
    assert result.after_opaque <= 4
    assert after.colors.opaque <= 4
    assert after.geometry.nodes == before.geometry.nodes
    assert after.geometry.paths == before.geometry.paths
    assert _paths(result.svg) == _paths(SIX_COLOURS)
    assert result.divergence is None
    assert result.mean_delta_e >= 0
    assert result.max_delta_e >= result.mean_delta_e


def test_enforcement_is_deterministic_and_idempotent() -> None:
    first = enforce_palette(SIX_COLOURS, 4, "max")
    second = enforce_palette(SIX_COLOURS, 4, "max")
    assert first.svg == second.svg
    assert first.merged == second.merged

    repeat = enforce_palette(first.svg, 4, "max")
    assert not repeat.changed
    assert repeat.after_opaque == first.after_opaque
    assert repeat.svg == first.svg


def test_translucent_paints_keep_their_alpha_in_default_mode() -> None:
    result = enforce_palette(TRANSLUCENT, 3, "max")
    assert "#ff000080" in result.svg
    assert measure(result.svg).colors.opaque <= 3
    assert measure(result.svg).colors.translucent >= 1

    strict = enforce_palette(TRANSLUCENT, 3, "max", count_transparency=True)
    assert strict.after_opaque <= 3
    assert measure(strict.svg).colors.actual <= 3


def test_line_default_fill_is_not_a_palette_entry() -> None:
    """The quantiser must count the same visible colours as the certificate."""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
      <rect width="100" height="100" fill="#ffffff"/>
      <rect x="0" y="0" width="40" height="40" fill="#ff0000"/>
      <rect x="50" y="50" width="40" height="40" fill="#0000ff"/>
      <line x1="0" y1="0" x2="100" y2="0" stroke="#00ff00" stroke-width="2"/>
    </svg>"""
    result = enforce_palette(svg, 2, "max")
    assert result.before_opaque == measure(svg).colors.opaque == 4
    assert result.after_opaque <= 2
    assert result.divergence is None
    assert measure(result.svg).colors.opaque == result.after_opaque


def test_fully_transparent_stop_is_not_a_palette_entry() -> None:
    """A stop painted with zero effective opacity is invisible to the measurer."""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
      <defs><linearGradient id="g">
        <stop offset="0" stop-color="#ff0000"/>
        <stop offset="1" stop-color="#ff00ff" stop-opacity="0"/>
      </linearGradient></defs>
      <rect width="100" height="100" fill="#ffffff"/>
      <rect x="0" y="0" width="40" height="40" fill="#00ff00"/>
      <rect x="50" y="50" width="40" height="40" fill="#0000ff"/>
    </svg>"""
    measured = measure(svg).colors.opaque
    result = enforce_palette(svg, 4, "max")
    assert measured == 4
    assert result.before_opaque == measured
    assert result.after_opaque == measured
    assert result.divergence is None


def test_exact_mode_reports_unreachable_target() -> None:
    two = SIX_COLOURS.split('  <rect x="30" y="0"')[0] + "</svg>"
    result = enforce_palette(two, 4, "exact")
    assert not result.changed
    assert result.divergence == "fewer-distinct-colors-than-requested"


def test_no_target_leaves_document_untouched() -> None:
    result = enforce_palette(SIX_COLOURS, None, "max")
    assert not result.changed
    assert result.svg == SIX_COLOURS
