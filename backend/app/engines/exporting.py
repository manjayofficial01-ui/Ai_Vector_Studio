"""Export engine. Every SVG export passes the security boundary again."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any

from app.engines.accessibility import DEFAULT_TITLE, describe_artifact, ensure_accessibility
from app.engines.artifact import measure
from app.engines.assurance import attach_certificate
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
        content = re.sub(r">\s+<", "><", content)
        content = re.sub(r"\s{2,}", " ", content).strip()

    # Every profile carries accessible semantics; full profiles also carry the
    # certificate measured on the bytes being exported and, when known, provenance.
    certificate = measure(content)
    description = describe_artifact("the exported artwork", certificate, "export")
    content, _ = ensure_accessibility(content, DEFAULT_TITLE, description)
    if profile not in LEAN_PROFILES:
        content = attach_certificate(content, certificate, provenance)
    return content


def build_export(
    svg: str,
    format_: str,
    project: dict | None = None,
    filename: str = "vector-studio",
    provenance: dict[str, Any] | None = None,
) -> dict[str, str]:
    if format_ in {"svg", "svg-browser", "svg-editor", "svg-compact"}:
        return {
            "content": _profile_svg(svg, format_, provenance),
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
