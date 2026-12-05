"""Named spot-colour mapping, separation metadata and Adobe Swatch Exchange export.

The mapper is deterministic: every paint declaration is snapped to the nearest
supplied swatch in CIELAB, and unmatched paints are reported rather than
silently changed. The resulting SVG carries ``data-ink`` on painted elements
and a ``vs-separations`` metadata block that the ASE exporter and preflight
reader use without re-parsing the artwork.
"""

from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from app.engines.artifact import parse_paint
from app.engines.palette import _distance, _hex, _rewrite, collect_declarations
from app.engines.provenance import attach_metadata, read_metadata
from app.engines.svg_security import localname, parse_xml, sanitize_svg
from app.models.schemas import SpotColor

SEPARATIONS_ID = "vs-separations"


@dataclass
class SpotColorResult:
    svg: str
    swatches: list[dict[str, Any]] = field(default_factory=list)
    matched: int = 0
    unmatched: int = 0
    divergence: str | None = None


def _rgb(hex_value: str) -> tuple[int, int, int] | None:
    parsed = parse_paint(hex_value)
    if parsed.kind != "color" or parsed.rgba is None:
        return None
    return parsed.rgba[:3]


def _label(spot: SpotColor) -> str:
    return spot.pantone or spot.name


def apply_spot_colors(
    svg: str,
    spots: list[SpotColor],
    tolerance: float = 1.0,
    *,
    knockout: bool = False,
    overprint_fill: bool = False,
    overprint_stroke: bool = False,
) -> SpotColorResult:
    """Snap paints to named swatches and attach separation metadata.

    ``tolerance`` follows the same 0-2 scale as the brand-palette pass: 1.0 is
    roughly ΔE 50 CIE76, 2.0 disables the limit. Unmatched declarations are
    counted and left untouched so a print shop can see what needs attention.
    """
    if not spots:
        return SpotColorResult(svg=svg)

    targets: list[tuple[SpotColor, tuple[int, int, int]]] = []
    for spot in spots:
        rgb = _rgb(spot.hex)
        if rgb is not None:
            targets.append((spot, rgb))
    if not targets:
        return SpotColorResult(svg=svg)

    max_de = float("inf") if tolerance >= 2.0 else max(0.0, float(tolerance)) * 50.0
    root = parse_xml(svg)
    declarations = collect_declarations(root)
    matched = 0
    unmatched = 0
    uses: dict[str, int] = {spot.name: 0 for spot in spots}

    for declaration in declarations:
        r, g, b, alpha = declaration.rgba
        if alpha == 0:
            continue
        rgb = (r, g, b)
        best_spot, best_rgb = min(
            targets,
            key=lambda item: (_distance(rgb, item[1]), item[0].name),
        )
        best_de = _distance(rgb, best_rgb)
        if best_de <= max_de:
            if best_rgb != rgb:
                _rewrite(declaration, (*best_rgb, alpha))
            declaration.element.set("data-ink", _label(best_spot))
            uses[best_spot.name] += 1
            matched += 1
        else:
            unmatched += 1

    if knockout:
        for element in root.iter():
            fill = (element.get("fill") or "").strip().lower()
            style = (element.get("style") or "").lower()
            if fill in {"#ffffff", "#fff", "white"} or "fill:#ffffff" in style or "fill:#fff" in style:
                element.set("data-knockout", "true")
    if overprint_fill or overprint_stroke:
        for element in root.iter():
            if localname(element.tag) not in {
                "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan"
            }:
                continue
            if overprint_fill and element.get("fill") not in {None, "none"}:
                element.set("data-overprint-fill", "true")
            if overprint_stroke and element.get("stroke") not in {None, "none"}:
                element.set("data-overprint-stroke", "true")

    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    swatches = [
        {
            "name": spot.name,
            "hex": spot.hex,
            "pantone": spot.pantone,
            "uses": uses.get(spot.name, 0),
        }
        for spot in spots
    ]
    metadata = {
        "swatches": swatches,
        "unused": [spot.name for spot in spots if uses.get(spot.name, 0) == 0],
        "knockout": knockout,
        "overprintFill": overprint_fill,
        "overprintStroke": overprint_stroke,
        "matched": matched,
        "unmatched": unmatched,
    }
    try:
        serialised = attach_metadata(serialised, [(SEPARATIONS_ID, json.dumps(metadata, sort_keys=True))])
    except Exception:
        pass
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return SpotColorResult(
            svg=svg,
            swatches=swatches,
            matched=matched,
            unmatched=unmatched,
            divergence="rejected-by-sanitizer",
        )
    return SpotColorResult(
        svg=checked.svg,
        swatches=swatches,
        matched=matched,
        unmatched=unmatched,
    )


def separation_swatches(svg: str) -> list[dict[str, Any]]:
    """Read named swatches from metadata, falling back to the measured palette."""
    metadata = read_metadata(svg, SEPARATIONS_ID)
    if metadata and isinstance(metadata.get("swatches"), list):
        return [entry for entry in metadata["swatches"] if isinstance(entry, dict)]

    try:
        from app.engines.artifact import measure

        palette = measure(svg).colors.palette
    except Exception:
        palette = []
    return [
        {"name": f"Color {index + 1}", "hex": entry["hex"], "pantone": None, "uses": entry.get("uses", 0)}
        for index, entry in enumerate(palette)
        if isinstance(entry, dict) and entry.get("hex")
    ]


def _utf16_name(name: str) -> bytes:
    payload = (name + "\x00").encode("utf-16-be")
    return struct.pack(">H", len(payload) // 2) + payload


def _ase_block(block_type: int, payload: bytes) -> bytes:
    return struct.pack(">HI", block_type, len(payload)) + payload


def ase_bytes(svg: str) -> bytes:
    """Build an Adobe Swatch Exchange file from the artifact's named swatches."""
    swatches = separation_swatches(svg)
    if not swatches:
        raise ValueError("No swatches available for ASE export")
    blocks: list[bytes] = []
    blocks.append(_ase_block(0xC001, _utf16_name("Ai_Vector_Studio")))
    for index, swatch in enumerate(swatches):
        rgb = _rgb(str(swatch.get("hex", "")))
        if rgb is None:
            continue
        name = str(swatch.get("pantone") or swatch.get("name") or f"Color {index + 1}")
        payload = _utf16_name(name)
        payload += b"RGB "
        payload += struct.pack(">fff", rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
        # 0 = global, 1 = spot, 2 = normal. Named production swatches are spot.
        payload += struct.pack(">H", 1 if swatch.get("pantone") else 2)
        blocks.append(_ase_block(0x0001, payload))
    blocks.append(_ase_block(0xC002, b""))
    header = b"ASEF" + struct.pack(">HHI", 1, 0, len(blocks))
    return header + b"".join(blocks)
