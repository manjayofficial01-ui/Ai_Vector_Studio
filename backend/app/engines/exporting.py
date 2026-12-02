"""Export engine. Every SVG export passes the security boundary again."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

from app.engines.svg_security import localname, parse_xml, sanitize_svg


def _profile_svg(svg: str, profile: str) -> str:
    checked = sanitize_svg(svg)
    if checked.errors or not checked.svg:
        raise ValueError("Refusing to export unsafe SVG")
    if profile == "svg":
        return checked.svg
    root = parse_xml(checked.svg)
    if profile == "svg-browser":
        root.set("preserveAspectRatio", "xMidYMid meet")
        for element in list(root):
            if localname(element.tag) in {"metadata", "desc"}:
                root.remove(element)
    elif profile == "svg-editor":
        root.set("version", "1.1")
    elif profile == "svg-compact":
        result = ET.tostring(root, encoding="unicode", short_empty_elements=True)
        result = re.sub(r">\s+<", "><", result)
        return re.sub(r"\s{2,}", " ", result).strip()
    return ET.tostring(root, encoding="unicode", short_empty_elements=True)


def build_export(
    svg: str, format_: str, project: dict | None = None, filename: str = "vector-studio"
) -> dict[str, str]:
    if format_ in {"svg", "svg-browser", "svg-editor", "svg-compact"}:
        return {
            "content": _profile_svg(svg, format_),
            "mime": "image/svg+xml",
            "filename": f"{filename}.svg",
        }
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
