"""Semantic layer engine: build a hierarchical, nameable scene tree from SVG."""

from __future__ import annotations

from typing import Any

from app.engines.svg_security import localname, parse_xml

FRIENDLY = {
    "g": "Group",
    "rect": "Rectangle",
    "circle": "Circle",
    "ellipse": "Ellipse",
    "line": "Line",
    "polyline": "Polyline",
    "polygon": "Polygon",
    "path": "Path",
    "text": "Text",
    "tspan": "Text span",
    "defs": "Definitions",
    "linearGradient": "Linear gradient",
    "radialGradient": "Radial gradient",
    "clipPath": "Clip path",
    "mask": "Mask",
    "pattern": "Pattern",
    "symbol": "Symbol",
    "use": "Instance",
    "filter": "Filter",
}

HIDDEN_ATTRS = {"xmlns", "xmlns:xlink", "version", "id", "class"}


def readable_name(element: Any, index: int) -> str:
    identifier = element.get("id")
    if identifier:
        return identifier.replace("-", " ").replace("_", " ").title()
    tag = localname(element.tag)
    return f"{FRIENDLY.get(tag, tag.title())} {index}"


def _is_visible(element: Any) -> bool:
    if element.get("display") == "none":
        return False
    if element.get("visibility") in {"hidden", "collapse"}:
        return False
    style = element.get("style") or ""
    for part in style.split(";"):
        if ":" not in part:
            continue
        prop, val = part.split(":", 1)
        prop_name = prop.strip().lower()
        val_lower = val.strip().lower()
        if prop_name == "display" and val_lower == "none":
            return False
        if prop_name == "visibility" and val_lower in {"hidden", "collapse"}:
            return False
    return True


def build_scene_tree(svg: str) -> dict[str, Any]:
    root = parse_xml(svg)
    counters: dict[str, int] = {}
    counts: dict[str, int] = {}

    def build(element: Any) -> dict[str, Any]:
        tag = localname(element.tag)
        counters[tag] = counters.get(tag, 0) + 1
        counts[tag] = counts.get(tag, 0) + 1
        node = {
            "id": element.get("id") or f"node-{tag}-{counters[tag]}",
            "name": readable_name(element, counters[tag]),
            "tag": tag,
            "attributes": {
                localname(k): v for k, v in element.attrib.items() if localname(k) not in HIDDEN_ATTRS
            },
            "text": (element.text or "").strip()[:200] if tag in {"text", "tspan"} else "",
            "visible": _is_visible(element),
            "locked": False,
            "children": [build(child) for child in element],
        }
        return node

    tree = build(root)
    return {
        "tree": tree,
        "stats": {
            "elements": sum(counts.values()),
            "byTag": counts,
            "groups": counts.get("g", 0),
            "paths": counts.get("path", 0),
            "textNodes": counts.get("text", 0),
            "gradients": counts.get("linearGradient", 0) + counts.get("radialGradient", 0),
        },
    }
