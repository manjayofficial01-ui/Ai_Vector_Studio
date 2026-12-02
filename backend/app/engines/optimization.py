"""Loss-aware SVG optimization with three explicit presets."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET

from app.engines.svg_security import localname, parse_xml, sanitize_svg

NUMBER = re.compile(r"-?\d+\.?\d*(?:[eE][+-]?\d+)?")


def _round_numbers(value: str, digits: int) -> str:
    def replace(match: re.Match[str]) -> str:
        try:
            number = float(match.group(0))
            rounded = round(number, digits)
            return str(int(rounded)) if rounded == int(rounded) else f"{rounded:.{digits}f}".rstrip("0").rstrip(".")
        except ValueError:
            return match.group(0)

    return NUMBER.sub(replace, value)


def _used_references(root: ET.Element) -> set[str]:
    refs: set[str] = set()
    for element in root.iter():
        for key, value in element.attrib.items():
            if localname(key) == "href" and value.startswith("#"):
                refs.add(value[1:])
            for match in re.findall(r"url\s*\(\s*#([^)]+)\)", value):
                refs.add(match)
    return refs


def optimize(svg: str, preset: str = "balanced") -> dict[str, object]:
    root = parse_xml(svg)
    changes: list[str] = []

    removable = {"metadata", "title", "desc"}
    if preset == "minimize":
        for element in list(root):
            if localname(element.tag) in removable:
                root.remove(element)
                changes.append("Removed metadata")

    # Remove unused definitions.
    refs = _used_references(root)
    for defs in list(root):
        if localname(defs.tag) != "defs":
            continue
        for child in list(defs):
            identifier = child.get("id")
            if identifier and identifier not in refs:
                defs.remove(child)
                changes.append(f"Removed unused definition #{identifier}")

    if preset in {"balanced", "minimize"}:
        digits = 2 if preset == "balanced" else 1
        numeric_keys = {
            "x", "y", "width", "height", "cx", "cy", "r", "rx", "ry",
            "x1", "x2", "y1", "y2", "opacity", "stroke-width", "d", "points",
        }
        for element in root.iter():
            for key, value in list(element.attrib.items()):
                if localname(key) in numeric_keys:
                    element.set(key, _round_numbers(value, digits))
        changes.append(f"Reduced numeric precision to {digits} decimals")

    if preset == "minimize":
        for parent in list(root.iter()):
            for child in list(parent):
                if localname(child.tag) == "g" and len(child) == 1 and not child.attrib:
                    only = child[0]
                    index = list(parent).index(child)
                    parent.remove(child)
                    parent.insert(index, only)
                    changes.append("Flattened redundant group")
        for element in list(root.iter()):
            if localname(element.tag) == "g" and not len(element) and not element.attrib:
                parent = next((p for p in root.iter() if element in list(p)), None)
                if parent is not None:
                    parent.remove(element)
                    changes.append("Removed empty group")

    serialized = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    if preset == "minimize":
        serialized = re.sub(r">\s+<", "><", serialized)

    checked = sanitize_svg(serialized)
    if checked.errors:
        return {
            "svg": svg,
            "original_bytes": len(svg.encode("utf-8")),
            "optimized_bytes": len(svg.encode("utf-8")),
            "changes": ["Optimization rejected by security boundary; original kept"],
        }

    return {
        "svg": checked.svg,
        "original_bytes": len(svg.encode("utf-8")),
        "optimized_bytes": len((checked.svg or "").encode("utf-8")),
        "changes": changes,
    }
