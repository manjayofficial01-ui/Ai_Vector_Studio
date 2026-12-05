"""Deterministic print/cut preflight for production SVG.

The checks are intentionally conservative and explainable: every issue names
the element count and the threshold that fired. Geometry is approximated from
declared primitives and path coordinates; transforms are not flattened, so a
transformed tiny object may be reported at its untransformed size. That is
called out in the report metrics rather than hidden.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import Any

from app.engines.palette import collect_declarations
from app.engines.svg_security import localname, parse_xml
from app.models.schemas import PreflightIssue, PreflightReport

_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_GRAPHIC = frozenset(
    {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan"}
)


def _style_value(element: ET.Element, key: str) -> str | None:
    style = element.get("style") or ""
    for declaration in style.split(";"):
        if ":" not in declaration:
            continue
        name, _, value = declaration.partition(":")
        if name.strip() == key:
            return value.strip()
    return element.get(key)


def _length_mm(value: str | None, dpi: float) -> float | None:
    if value is None:
        return None
    raw = value.strip().lower()
    match = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))\s*(mm|cm|in|pt|pc|px)?", raw)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or "px"
    factor = {
        "mm": 1.0,
        "cm": 10.0,
        "in": 25.4,
        "pt": 25.4 / 72.0,
        "pc": 25.4 / 6.0,
        "px": 25.4 / dpi,
    }[unit]
    return number * factor


def _mm_per_unit(root: ET.Element, dpi: float) -> tuple[float, float | None, float | None]:
    view_box = [float(part) for part in (root.get("viewBox") or "0 0 100 100").split()]
    width_units = view_box[2] if len(view_box) >= 4 else 100.0
    height_units = view_box[3] if len(view_box) >= 4 else 100.0
    width_mm = _length_mm(root.get("width"), dpi)
    height_mm = _length_mm(root.get("height"), dpi)
    scale = width_mm / width_units if width_mm and width_units else 25.4 / dpi
    if height_mm and height_units:
        # Prefer the smaller scale so a non-uniform document cannot hide a
        # too-thin stroke on either axis.
        scale = min(scale, height_mm / height_units)
    return scale, width_mm, height_mm


def _bbox(element: ET.Element) -> tuple[float, float, float, float] | None:
    tag = localname(element.tag)
    try:
        if tag == "rect":
            x, y = float(element.get("x", 0)), float(element.get("y", 0))
            return x, y, x + float(element.get("width", 0)), y + float(element.get("height", 0))
        if tag == "circle":
            cx, cy, r = float(element.get("cx", 0)), float(element.get("cy", 0)), float(element.get("r", 0))
            return cx - r, cy - r, cx + r, cy + r
        if tag == "ellipse":
            cx, cy = float(element.get("cx", 0)), float(element.get("cy", 0))
            rx, ry = float(element.get("rx", 0)), float(element.get("ry", 0))
            return cx - rx, cy - ry, cx + rx, cy + ry
        if tag in {"line", "polyline", "polygon"}:
            values = [float(value) for value in _NUMBER.findall(element.get("points", ""))]
        elif tag == "path":
            values = [float(value) for value in _NUMBER.findall(element.get("d", ""))]
        else:
            return None
    except ValueError:
        return None
    if len(values) < 2:
        return None
    xs, ys = values[0::2], values[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _closed_path(element: ET.Element) -> bool:
    d = (element.get("d") or "").strip()
    return bool(re.search(r"[Zz]\s*$", d))


def _issue(issues: list[PreflightIssue], severity: str, code: str, message: str, count: int) -> None:
    if count:
        issues.append(PreflightIssue(severity=severity, code=code, message=message, count=count))


def run_preflight(
    svg: str,
    *,
    dpi: float = 96.0,
    min_stroke_mm: float | None = None,
    min_gap_mm: float | None = None,
    max_colors: int | None = None,
) -> PreflightReport:
    root = parse_xml(svg)
    scale, width_mm, height_mm = _mm_per_unit(root, dpi)
    issues: list[PreflightIssue] = []

    elements = [element for element in root.iter() if localname(element.tag) in _GRAPHIC]
    paths = [element for element in elements if localname(element.tag) == "path"]
    text = [element for element in elements if localname(element.tag) in {"text", "tspan"}]
    rasters = [element for element in root.iter() if localname(element.tag) == "image"]

    open_paths = [element for element in paths if not _closed_path(element)]
    _issue(
        issues,
        "warning",
        "open-paths",
        "Open paths are present; close them before cutting or confirm they are score/engrave lines.",
        len(open_paths),
    )

    normalised: dict[str, int] = {}
    for element in paths:
        d = re.sub(r"\s+", "", element.get("d", ""))
        if d:
            normalised[d] = normalised.get(d, 0) + 1
    duplicates = sum(count - 1 for count in normalised.values() if count > 1)
    _issue(
        issues,
        "warning",
        "duplicate-paths",
        "Duplicate path geometry is present; merge it before production to avoid double cuts/ink.",
        duplicates,
    )

    if min_stroke_mm is not None:
        thin = 0
        for element in elements:
            stroke = _style_value(element, "stroke")
            if not stroke or stroke == "none":
                continue
            width = _style_value(element, "stroke-width")
            if width is None:
                continue
            try:
                actual = float(width) * scale
            except ValueError:
                continue
            if actual < min_stroke_mm:
                thin += 1
        _issue(
            issues,
            "error",
            "min-stroke",
            f"Strokes thinner than {min_stroke_mm:g} mm are present.",
            thin,
        )

    if min_gap_mm is not None:
        boxes = [(element, _bbox(element)) for element in elements]
        boxes = [(element, box) for element, box in boxes if box is not None][:300]
        close_pairs = 0
        for index, (_, first) in enumerate(boxes):
            for _, second in boxes[index + 1 :]:
                dx = max(0.0, max(first[0], second[0]) - min(first[2], second[2]))
                dy = max(0.0, max(first[1], second[1]) - min(first[3], second[3]))
                gap = math.hypot(dx, dy) * scale
                if 0.0 < gap < min_gap_mm:
                    close_pairs += 1
        _issue(
            issues,
            "warning",
            "min-gap",
            f"Bounding boxes closer than {min_gap_mm:g} mm are present (bbox approximation; transforms not flattened).",
            close_pairs,
        )

    tiny = 0
    for _, box in [(element, _bbox(element)) for element in elements]:
        if box is None:
            continue
        area_mm2 = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1]) * scale * scale
        if 0.0 < area_mm2 < 0.5:
            tiny += 1
    _issue(
        issues,
        "warning",
        "tiny-objects",
        "Objects smaller than 0.5 mm² are present; confirm they are intentional.",
        tiny,
    )

    _issue(
        issues,
        "warning",
        "text-not-outlined",
        "Live text is present; outline it before sending to a print/cut workflow.",
        len(text),
    )
    _issue(
        issues,
        "error",
        "raster-content",
        "Raster images are embedded; production output must be true vector.",
        len(rasters),
    )

    declarations = collect_declarations(root)
    colors = {(d.rgba[0], d.rgba[1], d.rgba[2]) for d in declarations if d.rgba[3] > 0}
    if max_colors is not None and len(colors) > max_colors:
        _issue(
            issues,
            "error",
            "color-count",
            f"Artwork uses {len(colors)} colours; the configured limit is {max_colors}.",
            len(colors) - max_colors,
        )
    white = sum(
        1
        for d in declarations
        if d.key in {"fill", "stroke"} and (d.rgba[0], d.rgba[1], d.rgba[2]) == (255, 255, 255)
    )
    _issue(
        issues,
        "warning",
        "white-underbase",
        "White fills/strokes are present; confirm whether a knockout or underbase is intended.",
        white,
    )

    metrics: dict[str, Any] = {
        "width_mm": round(width_mm, 3) if width_mm else None,
        "height_mm": round(height_mm, 3) if height_mm else None,
        "mm_per_unit": round(scale, 6),
        "elements": len(elements),
        "paths": len(paths),
        "colors": len(colors),
        "open_paths": len(open_paths),
        "duplicate_paths": duplicates,
        "tiny_objects": tiny,
        "text_elements": len(text),
        "raster_images": len(rasters),
        "transforms_flattened": False,
    }
    return PreflightReport(ok=not any(issue.severity == "error" for issue in issues), issues=issues, metrics=metrics)
