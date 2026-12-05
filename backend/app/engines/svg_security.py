"""Strict SVG parsing, sanitization and resource limits.

All model-generated and uploaded SVG is untrusted. This module is the
authoritative server-side boundary. Client preview uses a matching allow-list.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from defusedxml import ElementTree as DefusedET

from app.config import settings

SVG_NS = "http://www.w3.org/2000/svg"
XML_NS = "http://www.w3.org/XML/1998/namespace"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
# Qualified names survive re-serialisation with these prefixes instead of
# generated ns0/ns1 aliases, so the client sees the same attribute names.
ET.register_namespace("xml", XML_NS)
ET.register_namespace("xlink", XLINK_NS)

ALLOWED_ELEMENTS = frozenset(
    {
        "svg", "g", "defs", "title", "desc", "metadata",
        "rect", "circle", "ellipse", "line", "polyline", "polygon", "path",
        "text", "tspan", "textPath",
        "linearGradient", "radialGradient", "stop", "pattern",
        "mask", "clipPath", "symbol", "use", "marker",
        "filter", "feGaussianBlur", "feOffset", "feMerge", "feMergeNode",
        "feBlend", "feColorMatrix", "feComponentTransfer",
        "feFuncR", "feFuncG", "feFuncB", "feFuncA", "feComposite",
        "feFlood", "feDropShadow",
    }
)

ALLOWED_ATTRIBUTES = frozenset(
    {
        "id", "class", "style", "transform", "opacity", "color",
        "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width",
        "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
        "stroke-dashoffset", "stroke-opacity", "paint-order",
        "visibility", "display", "clip-path", "mask", "filter",
        "font-family", "font-size", "font-weight", "font-style",
        "text-anchor", "dominant-baseline", "letter-spacing",
        "xml:space", "vector-effect", "viewBox", "width", "height",
        "x", "y", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2",
        "points", "d", "offset", "stop-color", "stop-opacity",
        "gradientUnits", "gradientTransform", "spreadMethod", "fx", "fy",
        "patternUnits", "patternContentUnits", "patternTransform",
        "preserveAspectRatio", "clipPathUnits", "maskUnits",
        "maskContentUnits", "filterUnits", "primitiveUnits",
        "stdDeviation", "dx", "dy", "in", "in2", "mode", "type",
        "values", "tableValues", "slope", "intercept", "amplitude",
        "exponent", "result", "href", "role", "aria-label", "target",
        "aria-labelledby", "aria-describedby", "focusable",
        "refX", "refY", "markerWidth", "markerHeight", "orient",
        "markerUnits", "startOffset", "method",
        # Production annotations. These are inert strings consumed by the
        # separation/DXF exporters and preflight, never by a renderer.
        "data-ink", "data-knockout", "data-overprint-fill",
        "data-overprint-stroke", "data-cut", "data-kerf-mm",
    }
)

NUMERIC_ATTRS = frozenset(
    {
        "width", "height", "x", "y", "cx", "cy", "r", "rx", "ry",
        "x1", "y1", "x2", "y2", "opacity", "fill-opacity",
        "stroke-opacity", "stroke-width", "stroke-dashoffset",
        "offset", "stop-opacity", "fx", "fy", "stdDeviation",
        "dx", "dy", "slope", "intercept", "amplitude", "exponent",
    }
)

# `\\url(` here deliberately matches an *escaped* url() token (the obfuscation
# form). Ordinary url() is validated by the dedicated loops below, which allow
# internal `#id` references and reject every external target.
UNSAFE_URL = re.compile(
    r"(javascript\s*:|data\s*:|vbscript\s*:|@import|expression\s*\(|behavior\s*:|\\url\s*\()",
    re.IGNORECASE,
)
PATH_COMMAND = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")
NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


@dataclass
class SanitizationIssue:
    severity: str
    code: str
    message: str
    line: int | None = None


@dataclass
class SanitizationResult:
    svg: str | None
    issues: list[SanitizationIssue] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> list[SanitizationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[SanitizationIssue]:
        return [i for i in self.issues if i.severity == "warning"]


def localname(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


XMLNS_NS = "http://www.w3.org/2000/xmlns/"
_QUALIFIED_EXCEPTIONS = frozenset(
    {"{" + XML_NS + "}space", "xml:space", "{" + XLINK_NS + "}href", "xlink:href"}
)


def _is_allowed_attribute(name: str) -> bool:
    if name.startswith("{" + XMLNS_NS + "}") or name == "xmlns":
        return True
    if name in _QUALIFIED_EXCEPTIONS:
        return True
    # Namespaces other than xml/xlink/xmlns are not part of the product's SVG
    # vocabulary; the client strips them too.
    if "}" in name or ":" in name:
        return False
    return name in ALLOWED_ATTRIBUTES


def strip_markdown(text: str) -> str:
    value = text.strip()
    value = re.sub(r"^\s*```(?:xml|svg|html)?\s*\n", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\n```\s*$", "", value)
    return value.strip()


def parse_xml(text: str) -> ET.Element:
    return DefusedET.fromstring(
        strip_markdown(text),
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )


def validate_css(value: str) -> bool:
    if UNSAFE_URL.search(value) or "<" in value or ">" in value:
        return False
    for match in re.finditer(r"url\s*\(\s*([^)]*)\)", value, re.IGNORECASE):
        target = match.group(1).strip().strip("'\"")
        if not target.startswith("#"):
            return False
    return True


def _validate_href(value: str) -> bool:
    value = value.strip()
    return value.startswith("#") and len(value) > 1 and not UNSAFE_URL.search(value)


def _validate_attribute(name: str, value: str, stats: dict[str, Any]) -> bool:
    local = localname(name)
    if local.startswith("on"):
        return False
    # Every attribute value is untrusted, including presentation attributes
    # such as fill, stroke, filter, clip-path and mask.
    if UNSAFE_URL.search(value):
        return False
    for url_match in re.finditer(r"url\s*\(\s*([^)]*)\)", value, re.IGNORECASE):
        target = url_match.group(1).strip().strip("'\"")
        if not target.startswith("#") or len(target) < 2:
            return False
    if local in {"href"} and name in {"href", "{http://www.w3.org/1999/xlink}href"}:
        return _validate_href(value)
    if name in {"href"} and not _validate_href(value):
        return False
    if local in {"style", "d"} and UNSAFE_URL.search(value):
        return False
    if local == "style" and not validate_css(value):
        return False
    if local == "d":
        count = len(PATH_COMMAND.findall(value))
        stats["path_commands"] += count
        # The cap is document-wide. A document with many small paths must not
        # slip through because each individual path stays under the limit.
        if stats["path_commands"] > settings.max_path_commands:
            raise ValueError("path command limit exceeded")
        valid_commands = set("MmLlHhVvCcSsQqTtAaZz")
        for token in re.findall(r"[A-Za-z]+", value):
            if token not in valid_commands and token not in {"e", "E"}:
                return False
    if local in NUMERIC_ATTRS:
        for token in re.findall(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|NaN|Infinity|-Infinity", value):
            if token.lower() in {"nan", "infinity", "-infinity"}:
                return False
            try:
                number = float(token)
            except ValueError:
                return False
            if number != number or number in (float("inf"), float("-inf")):
                return False
    return True


def _reference_ids(root: ET.Element) -> set[str]:
    refs: set[str] = set()
    for element in root.iter():
        for name, value in element.attrib.items():
            if localname(name) == "href" and value.startswith("#"):
                refs.add(value[1:])
            if name == "style":
                refs.update(m[1] for m in re.findall(r"url\s*\(\s*#([^)]+)\)", value))
            for key in ("fill", "stroke", "filter", "clip-path", "mask"):
                attr = element.get(key, "")
                match = re.fullmatch(r"url\s*\(\s*#([^)]+)\s*\)", attr.strip())
                if match:
                    refs.add(match.group(1))
    return refs


def canonicalize_ids(root: ET.Element) -> None:
    """Give every element a stable id so the semantic tree and editor agree."""
    counters: dict[str, int] = {}
    used = {element.get("id") for element in root.iter() if element.get("id")}
    for element in root.iter():
        tag = localname(element.tag)
        counters[tag] = counters.get(tag, 0) + 1
        if element.get("id"):
            continue
        candidate = f"node-{tag}-{counters[tag]}"
        suffix = 2
        while candidate in used:
            candidate = f"node-{tag}-{counters[tag]}-{suffix}"
            suffix += 1
        element.set("id", candidate)
        used.add(candidate)


MAX_REFERENCE_DEPTH = 64


def _check_reference_cycles(
    elements: dict[str, ET.Element],
) -> list[tuple[str, str]]:
    """Find reference cycles and over-deep chains without Python recursion.

    Returns ``(code, element_id)`` pairs. Both walks are O(V + E): the DFS is
    colour-based (grey = on the current stack), and the BFS uses the shortest
    distance from a root so a long chain is reported once rather than once per
    possible prefix.
    """
    problems: list[tuple[str, str]] = []
    graph = {
        element_id: sorted(ref for ref in _reference_ids(element) if ref in elements)
        for element_id, element in elements.items()
    }

    white, grey, black = 0, 1, 2
    colour: dict[str, int] = {}
    for start in sorted(graph):
        if colour.get(start, white) != white:
            continue
        colour[start] = grey
        stack: list[tuple[str, Any]] = [(start, iter(graph[start]))]
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                colour[node] = black
                stack.pop()
                continue
            state = colour.get(child, white)
            if state == grey:
                problems.append(("reference-cycle", child))
            elif state == white:
                colour[child] = grey
                stack.append((child, iter(graph[child])))

    indegree: dict[str, int] = {node: 0 for node in graph}
    for children in graph.values():
        for child in children:
            indegree[child] += 1
    roots = [node for node, degree in indegree.items() if degree == 0] or list(graph)
    queue: deque[tuple[str, int]] = deque((node, 0) for node in roots)
    visited: set[str] = set()
    reported_depth: set[str] = set()
    while queue:
        node, depth = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        if depth > MAX_REFERENCE_DEPTH:
            if node not in reported_depth:
                problems.append(("reference-depth", node))
                reported_depth.add(node)
            continue
        for child in graph[node]:
            if child not in visited:
                queue.append((child, depth + 1))
    return problems


def sanitize_svg(text: str) -> SanitizationResult:
    raw = strip_markdown(text)
    issues: list[SanitizationIssue] = []
    stats: dict[str, Any] = {
        "path_commands": 0,
        "elements": 0,
        "max_depth": 0,
        "removed_elements": 0,
        "removed_attributes": 0,
        "filters": 0,
        "raster_images": 0,
    }
    if len(raw.encode("utf-8")) > settings.max_svg_bytes:
        return SanitizationResult(
            None,
            [SanitizationIssue("error", "too-large", "SVG exceeds the configured size limit")],
            stats,
        )

    try:
        root = parse_xml(raw)
    except Exception as exc:  # defusedxml raises on DTD/entities as well as malformed XML
        return SanitizationResult(
            None,
            [SanitizationIssue("error", "xml-parse", f"Invalid XML: {str(exc)[:200]}")],
            stats,
        )

    if localname(root.tag) != "svg":
        return SanitizationResult(
            None,
            [SanitizationIssue("error", "root", "Document root must be an svg element")],
            stats,
        )

    def walk(element: ET.Element, depth: int) -> None:
        stats["elements"] += 1
        stats["max_depth"] = max(stats["max_depth"], depth)
        if stats["elements"] > settings.max_svg_elements:
            raise ValueError("element limit exceeded")
        if depth > settings.max_svg_depth:
            raise ValueError("nesting limit exceeded")

        for child in list(element):
            name = localname(child.tag)
            if name in {"script", "foreignObject", "iframe", "object", "embed", "image"}:
                if name == "image":
                    stats["raster_images"] += 1
                    severity, code = "error", "raster-image"
                else:
                    severity, code = "warning", "unsafe-element"
                element.remove(child)
                stats["removed_elements"] += 1
                issues.append(
                    SanitizationIssue(severity, code, f"Removed unsafe/raster element: {name}")
                )
                continue
            if name not in ALLOWED_ELEMENTS:
                element.remove(child)
                stats["removed_elements"] += 1
                issues.append(
                    SanitizationIssue("warning", "unknown-element", f"Removed unsupported element: {name}")
                )
                continue
            if name.startswith("fe"):
                stats["filters"] += 1
                if stats["filters"] > 40:
                    element.remove(child)
                    stats["removed_elements"] += 1
                    issues.append(
                        SanitizationIssue("warning", "filter-limit", "Removed filter above complexity limit")
                    )
                    continue
            walk(child, depth + 1)

        for name, value in list(element.attrib.items()):
            if len(value) > 16_000:
                del element.attrib[name]
                stats["removed_attributes"] += 1
                issues.append(
                    SanitizationIssue("warning", "attribute-length", f"Removed oversized attribute: {name}")
                )
                continue
            # The allow-list is authoritative: anything outside it goes, so the
            # server output matches what the client preview keeps. Namespace
            # declarations are not presentation attributes and are exempt.
            if not _is_allowed_attribute(name):
                del element.attrib[name]
                stats["removed_attributes"] += 1
                issues.append(
                    SanitizationIssue("warning", "unsupported-attribute", f"Removed unsupported attribute: {localname(name)}")
                )
                continue
            if not _validate_attribute(name, value, stats):
                del element.attrib[name]
                stats["removed_attributes"] += 1
                issues.append(
                    SanitizationIssue("warning", "unsafe-attribute", f"Removed unsafe attribute: {name}")
                )

    try:
        walk(root, 0)
    except ValueError as exc:
        return SanitizationResult(
            None,
            [SanitizationIssue("error", "resource-limit", str(exc))],
            stats,
        )

    # Unique identifiers and resolvable references. Duplicates are renamed in
    # document order and references are resolved to the nearest preceding
    # occurrence, so three identical ids do not collapse onto the last one.
    seen_ids: set[str] = set()
    id_map: dict[str, ET.Element] = {}
    renamed: dict[str, list[tuple[int, str]]] = {}
    for position, element in enumerate(root.iter()):
        raw_id = element.get("id")
        if not raw_id:
            continue
        candidate = raw_id
        suffix = 2
        while candidate in seen_ids:
            candidate = f"{raw_id}-{suffix}"
            suffix += 1
        if candidate != raw_id:
            renamed.setdefault(raw_id, []).append((position, candidate))
            element.set("id", candidate)
            issues.append(
                SanitizationIssue("warning", "duplicate-id", f"Renamed duplicate id {raw_id} to {candidate}")
            )
        seen_ids.add(candidate)
        id_map[candidate] = element

    if renamed:
        for position, element in enumerate(root.iter()):
            for name, value in list(element.attrib.items()):
                updated = value
                for raw_id, events in renamed.items():
                    target = raw_id
                    for event_position, candidate in events:
                        if event_position <= position:
                            target = candidate
                        else:
                            break
                    if target != raw_id:
                        updated = re.sub(
                            rf"#{re.escape(raw_id)}(?![\w.-])",
                            lambda _match, value=target: f"#{value}",
                            updated,
                        )
                if updated != value:
                    element.set(name, updated)

    refs = _reference_ids(root)
    for ref in sorted(refs - seen_ids):
        issues.append(
            SanitizationIssue("warning", "broken-reference", f"Internal reference #{ref} does not resolve")
        )

    for code, ref in _check_reference_cycles(id_map):
        message = (
            f"Cyclic internal reference through #{ref}"
            if code == "reference-cycle"
            else f"Reference chain through #{ref} exceeds {MAX_REFERENCE_DEPTH} hops"
        )
        issues.append(SanitizationIssue("warning", code, message))

    view_box = root.get("viewBox")
    if not view_box:
        issues.append(
            SanitizationIssue("warning", "missing-viewbox", "SVG root has no viewBox; added from width/height")
        )
        try:
            w = float(str(root.get("width", "1000")).replace("px", ""))
            h = float(str(root.get("height", "1000")).replace("px", ""))
            root.set("viewBox", f"0 0 {int(w)} {int(h)}")
        except ValueError:
            root.set("viewBox", "0 0 1000 1000")

    canonicalize_ids(root)

    if not root.tag.startswith("{") and "xmlns" not in root.attrib:
        root.set("xmlns", SVG_NS)

    serialized = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    return SanitizationResult(serialized, issues, stats)
