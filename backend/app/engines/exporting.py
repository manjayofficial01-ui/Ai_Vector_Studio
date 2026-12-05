"""Export engine. Every SVG export passes the security boundary again."""

from __future__ import annotations

import base64
import gzip
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from typing import Any

from app.engines.accessibility import DEFAULT_TITLE, describe_artifact, ensure_accessibility
from app.engines.artifact import measure
from app.engines.assurance import attach_certificate
from app.engines.spot_colors import ase_bytes
from app.engines.svg_security import localname, parse_xml, sanitize_svg

# Lean profiles stay lean: no certificate or provenance metadata is attached,
# and the accessibility pass only guarantees a title.
LEAN_PROFILES = frozenset({"svg-browser", "svg-compact"})


def _profile_svg(svg: str, profile: str, provenance: dict[str, Any] | None = None) -> str:
    checked = sanitize_svg(svg)
    if checked.errors or not checked.svg:
        raise ValueError("Refusing to export unsafe SVG")
    root = parse_xml(checked.svg)
    if profile in LEAN_PROFILES:
        # A lean export must not inherit the assurance metadata embedded in a
        # generated document; the profile is a promise about the published bytes.
        for element in list(root):
            if localname(element.tag) == "metadata":
                root.remove(element)
    if profile == "svg-browser":
        root.set("preserveAspectRatio", "xMidYMid meet")
    elif profile == "svg-editor":
        root.set("version", "1.1")
    content = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    if profile == "svg-compact":
        # Only collapse markup whitespace. A global `\s{2,}` substitution also
        # rewrites character data inside <text>, destroying intentional spacing.
        content = re.sub(r">\s+<", "><", content).strip()

    # Every profile carries accessible semantics; full profiles also carry the
    # certificate measured on the bytes being exported and, when known, provenance.
    certificate = measure(content)
    description = describe_artifact("the exported artwork", certificate, "export")
    content, _ = ensure_accessibility(content, DEFAULT_TITLE, description)
    if profile not in LEAN_PROFILES:
        content = attach_certificate(content, certificate, provenance)
    return content


def _path_subpaths(d: str) -> list[list[tuple[float, float]]]:
    """Minimal SVG path reader for DXF export.

    Supports the commands emitted by our tracer (M/L/C/Q/H/V/Z). Arc commands
    are approximated by a straight segment to their endpoint.
    """
    tokens = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", d)
    subpaths: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    x = y = start_x = start_y = 0.0
    index = 0
    command = ""
    relative = False

    def number() -> float:
        nonlocal index
        if index >= len(tokens):
            raise ValueError("Truncated SVG path data")
        value = float(tokens[index])
        index += 1
        return value

    def bezier(p0, p1, p2, p3, steps: int) -> list[tuple[float, float]]:
        result = []
        for step in range(1, steps + 1):
            t = step / steps
            u = 1 - t
            result.append(
                (
                    u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
                )
            )
        return result

    while index < len(tokens):
        if re.fullmatch(r"[A-Za-z]", tokens[index]):
            command = tokens[index]
            relative = command.islower()
            index += 1
            if command.upper() == "Z":
                if current:
                    current.append((start_x, start_y))
                    subpaths.append(current)
                    current = []
                    x, y = start_x, start_y
                continue
        if command.upper() == "M":
            px, py = number(), number()
            x, y = (x + px, y + py) if relative else (px, py)
            if current:
                subpaths.append(current)
            current = [(x, y)]
            start_x, start_y = x, y
            command = "l" if relative else "L"
        elif command.upper() == "L":
            px, py = number(), number()
            x, y = (x + px, y + py) if relative else (px, py)
            current.append((x, y))
        elif command.upper() == "H":
            px = number()
            x = x + px if relative else px
            current.append((x, y))
        elif command.upper() == "V":
            py = number()
            y = y + py if relative else py
            current.append((x, y))
        elif command.upper() == "C":
            c1 = (number(), number())
            c2 = (number(), number())
            end = (number(), number())
            if relative:
                c1 = (x + c1[0], y + c1[1])
                c2 = (x + c2[0], y + c2[1])
                end = (x + end[0], y + end[1])
            current.extend(bezier((x, y), c1, c2, end, 12))
            x, y = end
        elif command.upper() == "Q":
            control = (number(), number())
            end = (number(), number())
            if relative:
                control = (x + control[0], y + control[1])
                end = (x + end[0], y + end[1])
            c1 = (x + 2 / 3 * (control[0] - x), y + 2 / 3 * (control[1] - y))
            c2 = (end[0] + 2 / 3 * (control[0] - end[0]), end[1] + 2 / 3 * (control[1] - end[1]))
            current.extend(bezier((x, y), c1, c2, end, 8))
            x, y = end
        elif command.upper() == "A":
            _, _, _, _, _, px, py = (number() for _ in range(7))
            x, y = (x + px, y + py) if relative else (px, py)
            current.append((x, y))
        else:
            index += 1
    if current:
        subpaths.append(current)
    return [points for points in subpaths if len(points) >= 2]


def _binary(payload: bytes, mime: str, filename: str) -> dict[str, Any]:
    return {
        "content": base64.b64encode(payload).decode("ascii"),
        "encoding": "base64",
        "mime": mime,
        "filename": filename,
    }


def _vector_drawing(safe_svg: str):
    from io import BytesIO as _BytesIO
    from reportlab.graphics import renderPDF, renderPS
    from svglib.svglib import svg2rlg

    drawing = svg2rlg(_BytesIO(safe_svg.encode("utf-8")))
    if drawing is None:
        raise ValueError("SVG contains no drawable geometry")
    return drawing, renderPDF, renderPS


def _with_bleed(drawing, bleed_mm: float, units: str):
    """Wrap a reportlab drawing in a page box with a uniform bleed."""
    if bleed_mm <= 0:
        return drawing
    from reportlab.graphics.shapes import Drawing, Group

    points_per_unit = 72.0 / 25.4 if units == "mm" else 72.0
    bleed = bleed_mm * points_per_unit
    wrapper = Drawing(drawing.width + 2 * bleed, drawing.height + 2 * bleed)
    group = Group()
    group.add(drawing)
    group.translate(bleed, bleed)
    wrapper.add(group)
    return wrapper


def _dxf_bytes(safe_svg: str, dpi: int, units: str) -> bytes:
    import ezdxf

    document = ezdxf.new("R2010")
    modelspace = document.modelspace()
    scale = (25.4 if units == "mm" else 1.0) / dpi
    root = parse_xml(safe_svg)
    view_box = [float(part) for part in (root.get("viewBox") or "0 0 100 100").split()]
    offset_x, offset_y = view_box[0], view_box[1]
    for element in root.iter():
        if localname(element.tag) != "path":
            continue
        d = element.get("d", "")
        if not d:
            continue
        layer = (
            element.get("data-ink")
            or element.get("data-cut")
            or element.get("fill")
            or element.get("stroke")
            or "DEFAULT"
        )
        layer = re.sub(r"[^A-Za-z0-9_#.-]", "_", layer)[:32] or "DEFAULT"
        if layer not in document.layers:
            document.layers.add(layer)
        for points in _path_subpaths(d):
            converted = [
                ((px - offset_x) * scale, (view_box[3] - (py - offset_y)) * scale)
                for px, py in points
                if math.isfinite(px) and math.isfinite(py)
            ]
            if len(converted) >= 2:
                modelspace.add_lwpolyline(
                    converted,
                    close=points[0] == points[-1],
                    dxfattribs={"layer": layer},
                )
    buffer = io.StringIO()
    document.write(buffer)
    return buffer.getvalue().encode("utf-8")


def build_export(
    svg: str,
    format_: str,
    project: dict | None = None,
    filename: str = "vector-studio",
    provenance: dict[str, Any] | None = None,
    dpi: int = 96,
    units: str = "mm",
    bleed_mm: float = 0.0,
) -> dict[str, Any]:
    if format_ in {"svg", "svg-browser", "svg-editor", "svg-compact"}:
        return {
            "content": _profile_svg(svg, format_, provenance),
            "mime": "image/svg+xml",
            "filename": f"{filename}.svg",
        }
    if format_ == "svgz":
        payload = _profile_svg(svg, "svg", provenance).encode("utf-8")
        return _binary(gzip.compress(payload, mtime=0), "image/svg+xml", f"{filename}.svgz")
    if format_ in {"pdf", "eps"}:
        safe = _profile_svg(svg, "svg-editor", provenance)
        drawing, render_pdf, render_ps = _vector_drawing(safe)
        drawing = _with_bleed(drawing, bleed_mm, units)
        buffer = io.BytesIO()
        if format_ == "pdf":
            render_pdf.drawToFile(drawing, buffer)
            mime = "application/pdf"
        else:
            render_ps.drawToFile(drawing, buffer)
            mime = "application/postscript"
        return _binary(buffer.getvalue(), mime, f"{filename}.{format_}")
    if format_ == "dxf":
        safe = _profile_svg(svg, "svg-editor", provenance)
        return _binary(_dxf_bytes(safe, dpi, units), "application/dxf", f"{filename}.dxf")
    if format_ == "ase":
        safe = _profile_svg(svg, "svg-editor", provenance)
        return _binary(ase_bytes(safe), "application/octet-stream", f"{filename}.ase")
    if format_ == "raw":
        return {
            "content": svg,
            "mime": "text/plain; charset=utf-8",
            "filename": f"{filename}-raw.txt",
        }
    if format_ == "project":
        payload = {
            "schema": "vector-studio/project/1",
            "project": project or {},
            "svg": svg,
            "provenance": provenance,
            "exportedAt": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
        }
        return {
            "content": json.dumps(payload, ensure_ascii=False, indent=2),
            "mime": "application/json",
            "filename": f"{filename}.json",
        }
    raise ValueError(f"Unsupported export format: {format_}")
