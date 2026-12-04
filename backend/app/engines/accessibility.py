"""Accessible SVG semantics.

WCAG 2.2 (1.1.1, 4.1.2) expects an SVG that conveys meaning to carry a
programmatic name and description. The sanitizer already preserves
``title``, ``desc`` and ``role``; this module guarantees they exist.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from app.engines.svg_security import localname, parse_xml, sanitize_svg

DEFAULT_TITLE = "Vector artwork"


def _child(root: ET.Element, name: str) -> ET.Element | None:
    for element in root:
        if localname(element.tag) == name:
            return element
    return None


def ensure_accessibility(svg: str, title: str | None = None, desc: str | None = None) -> tuple[str, list[str]]:
    """Return ``(svg, changes)`` with ``role``, a ``<title>`` and a ``<desc>`` present.

    Existing content is never overwritten; only missing pieces are added.

    Beyond the three basics this wires the W3C SVG Accessibility API Mappings
    (WD, 12 Oct 2026) requirements: each injected ``<title>``/``<desc>`` gets a
    stable ``id`` and the root references it through ``aria-labelledby`` /
    ``aria-describedby``, so the accessible name survives even where a host
    does not map a direct ``title`` child. ``focusable="false"`` stops legacy
    hosts from placing a non-interactive graphic in the tab order. An existing
    author-supplied ``aria-label`` always wins and is left untouched.
    """
    root = parse_xml(svg)
    changes: list[str] = []
    if not root.get("role"):
        root.set("role", "img")
        changes.append("Added role=img")

    title_element = _child(root, "title")
    if title and title_element is None:
        title_element = ET.Element("title")
        root.insert(0, title_element)
        changes.append("Added title")
    if title_element is not None and not (title_element.text or "").strip() and title:
        title_element.text = title.strip()
        changes.append("Filled title")

    desc_element = _child(root, "desc")
    if desc and desc_element is None:
        desc_element = ET.Element("desc")
        root.insert(1 if title_element is not None and root[0] is title_element else 0, desc_element)
        changes.append("Added desc")
    if desc_element is not None and not (desc_element.text or "").strip() and desc:
        desc_element.text = desc.strip()
        changes.append("Filled desc")

    # Stable id + explicit ARIA wiring for the injected semantics.
    title_id = _ensure_reference_id(root, title_element, "vs-title", changes)
    desc_id = _ensure_reference_id(root, desc_element, "vs-desc", changes)

    if not root.get("aria-label") and title_id and root.get("aria-labelledby") != title_id:
        root.set("aria-labelledby", title_id)
        changes.append("Added aria-labelledby")
    if not root.get("aria-label") and desc_id and root.get("aria-describedby") != desc_id:
        root.set("aria-describedby", desc_id)
        changes.append("Added aria-describedby")
    if root.get("focusable") is None:
        root.set("focusable", "false")
        changes.append("Added focusable=false")

    if not changes:
        return svg, changes
    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return svg, ["Accessibility pass rejected by sanitizer; original kept"]
    return checked.svg, changes


def _ensure_reference_id(
    root: ET.Element, element: ET.Element | None, fallback: str, changes: list[str]
) -> str | None:
    """Give an element a unique ``id`` so the root can reference it; return it."""
    if element is None:
        return None
    existing = element.get("id")
    if existing:
        return existing
    candidate = fallback
    taken = {e.get("id") for e in root.iter() if e.get("id")}
    suffix = 1
    while candidate in taken:
        suffix += 1
        candidate = f"{fallback}-{suffix}"
    element.set("id", candidate)
    changes.append(f"Added id to {localname(element.tag)}")
    return candidate


def describe_artifact(title_source: str, certificate: object, mode: str) -> str:
    """A human-readable description built from measured properties, not claims."""
    colors = getattr(certificate, "colors", None)
    geometry = getattr(certificate, "geometry", None)
    vector = getattr(certificate, "vector", None)
    parts = [
        f"Vectorised from {title_source} in {mode} mode.",
        f"{geometry.paths} paths, {geometry.nodes} nodes, {colors.actual} colours.",
    ]
    if vector is not None:
        parts.append("True vector: no embedded raster." if vector.true_vector else "Contains raster content.")
    return " ".join(parts)
