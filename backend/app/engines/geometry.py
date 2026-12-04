"""Deterministic post-generation geometry cleanup for model-generated SVG.

Geometry-aware sibling to :mod:`app.engines.optimization`: five standalone
passes that repair the structural problems model output actually produces —
hairline seams between abutting fills, duplicated paths, near-axis line
wobble, viewBox/width/height drift and flat ungrouped draw order.

The local tracer already performs seam closing internally
(``tracer.py`` ``TraceConfig.seam_stroke_px``); this module exists because
MODEL-generated SVG gets nothing today — a model asked for gap-free regions
still emits white hairline seams between adjacent fills, and
:func:`close_seams` is the pass that repairs that after the fact.

Security contract (same as ``optimization.py``): every rewrite is serialized
and pushed through :func:`app.engines.svg_security.sanitize_svg`; if the
sanitizer refuses the rewrite the ORIGINAL input is returned unchanged with
``divergence="rejected-by-sanitizer"``. No pass ever bypasses
``svg_security``. Every pass is deterministic and idempotent — a second run
reports zero changes and zero counters.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from app.engines.semantic import readable_name
from app.engines.svg_security import localname, parse_xml, sanitize_svg

REJECTION_MESSAGE = "Geometry rewrite rejected by security boundary; original kept"

# Filled shapes that can carry a seam stroke. `text`/`tspan` are deliberately
# absent (stroking glyphs is a different feature) and so is `line` (a line has
# no enclosed area to close a seam around).
SHAPE_TAGS = frozenset({"path", "rect", "circle", "ellipse", "polygon", "polyline"})

# Elements considered when regrouping by colour.
DRAWING_TAGS = SHAPE_TAGS | {"line"}

# Geometry-only attributes a colour-regroup candidate may carry.
_GEOM_ATTRS = frozenset(
    {"x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2", "d", "points"}
)
_REGROUP_SAFE_ATTRS = _GEOM_ATTRS | {"fill", "opacity"}

# Sibling tags that never paint directly; they cannot interact with a moved
# path's paint and therefore never block a merge.
_NON_PAINTING_TAGS = frozenset(
    {
        "defs", "title", "desc", "metadata", "clipPath", "mask", "symbol",
        "pattern", "linearGradient", "radialGradient", "stop", "marker", "filter",
    }
)

_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_LENGTH = re.compile(r"^\s*(-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(px|pt)?\s*$", re.IGNORECASE)
_PATH_CMD = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")

_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}

_PAINT_STYLE_KEYS = frozenset({"fill", "stroke", "fill-rule", "opacity", "fill-opacity", "stroke-opacity"})


@dataclass
class GeometryResult:
    """Outcome of one geometry pass."""

    svg: str
    changes: list[str]
    metrics: dict[str, int | float | bool]
    divergence: str | None = None


def _zeroed(metrics: dict[str, int | float | bool]) -> dict[str, int | float | bool]:
    """Counters for a rejected rewrite: nothing was applied, so everything is zero."""
    out: dict[str, int | float | bool] = {}
    for key, value in metrics.items():
        if isinstance(value, bool):
            out[key] = False
        elif isinstance(value, int):
            out[key] = 0
        else:
            out[key] = 0.0
    return out


def _finalize(
    original: str,
    root: ET.Element,
    changes: list[str],
    metrics: dict[str, int | float | bool],
) -> GeometryResult:
    """Serialize ``root``, run it through the sanitizer, or fall back to the input.

    A pass that changed nothing returns the original input byte-for-byte —
    there is no rewrite to validate and re-serializing would only churn ids.
    """
    if not changes:
        return GeometryResult(original, [], metrics)
    serialized = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialized)
    if checked.errors:
        return GeometryResult(original, [REJECTION_MESSAGE], _zeroed(metrics), "rejected-by-sanitizer")
    return GeometryResult(checked.svg or original, changes, metrics)


def _style_map(element: ET.Element) -> dict[str, str]:
    """Split a ``style`` attribute into declarations (whitespace-trimmed)."""
    style = element.get("style")
    out: dict[str, str] = {}
    if not style:
        return out
    for part in style.split(";"):
        if ":" not in part:
            continue
        prop, value = part.split(":", 1)
        out[prop.strip()] = value.strip()
    return out


def _parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in parent}


def _effective_prop(
    element: ET.Element,
    prop: str,
    parents: dict[ET.Element, ET.Element],
    default: str | None,
) -> str | None:
    """Resolve an inherited presentation property: style wins, then attribute,
    then ancestors, stopping at the root."""
    node: ET.Element | None = element
    while node is not None:
        style = _style_map(node)
        if prop in style:
            return style[prop]
        value = node.attrib.get(prop)
        if value is not None:
            return value
        node = parents.get(node)
    return default


def _own_opacity(element: ET.Element) -> float | None:
    """``opacity`` is NOT inherited; it applies to the element itself only."""
    style = _style_map(element)
    raw = style.get("opacity", element.attrib.get("opacity"))
    if raw is None:
        return 1.0
    try:
        return float(raw.strip())
    except ValueError:
        return None


def _is_solid_paint(value: str | None) -> bool:
    """True for a plain colour (usable as a seam stroke / regroup fill)."""
    if value is None:
        return False
    text = value.strip().lower()
    if not text:
        return False
    if text in {"none", "transparent", "inherit", "initial", "unset", "revert", "context-fill", "context-stroke"}:
        return False
    if text.startswith("url("):
        return False
    return True


def _parse_length(text: str | None) -> float | None:
    """Parse a plain number or a ``px``/``pt`` value; anything else is None."""
    if text is None:
        return None
    match = _LENGTH.match(text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _fmt_num(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _fmt_coord(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    text = f"{value:.10f}".rstrip("0").rstrip(".")
    return text or "0"


def close_seams(svg: str, stroke_px: float = 0.6) -> GeometryResult:
    """Add a matching hairline stroke to unstroked opaque filled shapes.

    Eliminates sub-pixel anti-aliasing seams between abutting fills without
    introducing any new colours or changing geometry node counts.
    """
    if stroke_px <= 0:
        return GeometryResult(svg, [], {"seams_closed": 0})

    root = parse_xml(svg)
    parents = _parent_map(root)
    closed = 0
    width_text = _fmt_num(stroke_px)

    for element in root.iter():
        if localname(element.tag) not in SHAPE_TAGS:
            continue
        opacity = _own_opacity(element)
        if opacity is None or opacity < 1.0 - 1e-6:
            continue
        stroke = _effective_prop(element, "stroke", parents, "none")
        if stroke is not None and stroke.strip().lower() not in {"none", ""}:
            continue
        fill = _effective_prop(element, "fill", parents, "#000000")
        if not _is_solid_paint(fill):
            continue
        assert fill is not None
        element.set("stroke", fill.strip())
        element.set("stroke-width", width_text)
        if "stroke-linejoin" not in element.attrib and "stroke-linejoin" not in _style_map(element):
            element.set("stroke-linejoin", "round")
        closed += 1

    changes = [f"Closed seams on {closed} filled shape(s)"] if closed else []
    return _finalize(svg, root, changes, {"seams_closed": closed})


def _tokenize_path(d: str) -> list[str]:
    return re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", d)


def _snap_path_data(d: str, tan_tol: float) -> tuple[str, int]:
    """Snap near-horizontal / near-vertical ``L``/``l`` segments in path ``d``."""
    tokens = _tokenize_path(d)
    if not tokens:
        return d, 0

    out: list[str] = []
    snapped = 0
    i = 0
    cmd = ""
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0

    while i < len(tokens):
        tok = tokens[i]
        if _PATH_CMD.fullmatch(tok):
            cmd = tok
            out.append(cmd)
            i += 1
            if cmd in {"Z", "z"}:
                cx, cy = sx, sy
            continue

        upper = cmd.upper()
        rel = cmd.islower()
        arity = _ARITY.get(upper, 0)
        if arity == 0 or i + arity > len(tokens):
            out.append(tok)
            i += 1
            continue

        nums = [float(tokens[i + k]) for k in range(arity)]
        i += arity

        if upper == "M":
            nx = cx + nums[0] if rel else nums[0]
            ny = cy + nums[1] if rel else nums[1]
            cx, cy = nx, ny
            sx, sy = nx, ny
            out.extend(_fmt_coord(v) for v in nums)
            # Subsequent coordinate pairs after M/m are implicit L/l.
            cmd = "l" if rel else "L"
        elif upper == "L":
            dx = nums[0] if rel else nums[0] - cx
            dy = nums[1] if rel else nums[1] - cy
            if abs(dx) > 1e-9 and abs(dy) > 1e-9:
                if abs(dy) <= abs(dx) * tan_tol:
                    if rel:
                        nums[1] = 0.0
                    else:
                        nums[1] = cy
                    dy = 0.0
                    snapped += 1
                elif abs(dx) <= abs(dy) * tan_tol:
                    if rel:
                        nums[0] = 0.0
                    else:
                        nums[0] = cx
                    dx = 0.0
                    snapped += 1
            cx += dx
            cy += dy
            out.extend(_fmt_coord(v) for v in nums)
        elif upper == "H":
            cx = cx + nums[0] if rel else nums[0]
            out.append(_fmt_coord(nums[0]))
        elif upper == "V":
            cy = cy + nums[0] if rel else nums[0]
            out.append(_fmt_coord(nums[0]))
        elif upper in {"C", "S", "Q", "T"}:
            ex, ey = nums[-2], nums[-1]
            cx = cx + ex if rel else ex
            cy = cy + ey if rel else ey
            out.extend(_fmt_coord(v) for v in nums)
        elif upper == "A":
            ex, ey = nums[5], nums[6]
            cx = cx + ex if rel else ex
            cy = cy + ey if rel else ey
            out.extend(_fmt_coord(v) for v in nums)

    return " ".join(out), snapped


def snap_to_axis(svg: str, angle_deg: float = 2.0) -> GeometryResult:
    """Snap near-horizontal and near-vertical line segments to exact 0°/90°."""
    if angle_deg <= 0:
        return GeometryResult(svg, [], {"snapped_segments": 0})

    tan_tol = math.tan(math.radians(min(angle_deg, 15.0)))
    root = parse_xml(svg)
    snapped = 0

    for element in root.iter():
        tag = localname(element.tag)
        if tag == "line":
            x1 = _parse_length(element.get("x1") or "0")
            y1 = _parse_length(element.get("y1") or "0")
            x2 = _parse_length(element.get("x2") or "0")
            y2 = _parse_length(element.get("y2") or "0")
            if None in (x1, y1, x2, y2):
                continue
            assert x1 is not None and y1 is not None and x2 is not None and y2 is not None
            dx, dy = x2 - x1, y2 - y1
            if abs(dx) > 1e-9 and abs(dy) > 1e-9:
                if abs(dy) <= abs(dx) * tan_tol:
                    mid_y = _fmt_coord((y1 + y2) / 2.0)
                    element.set("y1", mid_y)
                    element.set("y2", mid_y)
                    snapped += 1
                elif abs(dx) <= abs(dy) * tan_tol:
                    mid_x = _fmt_coord((x1 + x2) / 2.0)
                    element.set("x1", mid_x)
                    element.set("x2", mid_x)
                    snapped += 1
        elif tag == "path" and element.get("d"):
            new_d, count = _snap_path_data(element.get("d", ""), tan_tol)
            if count:
                element.set("d", new_d)
                snapped += count

    changes = [f"Snapped {snapped} near-axis segment(s)"] if snapped else []
    return _finalize(svg, root, changes, {"snapped_segments": snapped})


def merge_duplicates(svg: str) -> GeometryResult:
    """Remove exact duplicate sibling drawing elements (ignoring unreferenced ids)."""
    root = parse_xml(svg)
    removed = 0
    referenced_ids = {
        match.group(1)
        for el in root.iter()
        for val in el.attrib.values()
        for match in re.finditer(r"#([A-Za-z_][\w:.-]*)", val)
    }

    for parent in root.iter():
        seen: set[tuple[str, tuple[tuple[str, str], ...], str]] = set()
        to_remove: list[ET.Element] = []
        for child in list(parent):
            tag = localname(child.tag)
            if tag not in DRAWING_TAGS:
                continue
            el_id = child.get("id")
            if el_id and el_id in referenced_ids:
                continue
            sig = (
                tag,
                tuple(sorted((k, v.strip()) for k, v in child.attrib.items() if k != "id")),
                (child.text or "").strip(),
            )
            if sig in seen:
                to_remove.append(child)
            else:
                seen.add(sig)
        for child in to_remove:
            parent.remove(child)
            removed += 1

    changes = [f"Removed {removed} duplicate shape(s)"] if removed else []
    return _finalize(svg, root, changes, {"duplicates_removed": removed})


def normalize_viewbox(svg: str) -> GeometryResult:
    """Ensure the root ``<svg>`` carries a clean space-separated ``viewBox``."""
    root = parse_xml(svg)
    raw_vb = root.get("viewBox")
    changed = False

    if not raw_vb or not raw_vb.strip():
        w = _parse_length(root.get("width"))
        h = _parse_length(root.get("height"))
        if w is not None and h is not None and w > 0 and h > 0:
            root.set("viewBox", f"0 0 {_fmt_num(w)} {_fmt_num(h)}")
            changed = True
    else:
        nums = _NUMBER.findall(raw_vb)
        if len(nums) == 4:
            normalized = " ".join(_fmt_num(float(n)) for n in nums)
            if normalized != raw_vb.strip():
                root.set("viewBox", normalized)
                changed = True

    changes = ["Normalized viewBox"] if changed else []
    return _finalize(svg, root, changes, {"viewbox_normalized": changed})


def regroup(svg: str, mode: str = "color") -> GeometryResult:
    """Group consecutive top-level drawing elements by ``color`` or ``semantic``."""
    if mode not in {"color", "semantic"}:
        return GeometryResult(svg, [], {"groups_created": 0})

    root = parse_xml(svg)
    parents = _parent_map(root)
    groups_created = 0

    if mode == "color":
        children = list(root)
        new_children: list[ET.Element] = []
        i = 0
        while i < len(children):
            el = children[i]
            tag = localname(el.tag)
            if tag not in DRAWING_TAGS or not set(el.attrib).issubset(_REGROUP_SAFE_ATTRS):
                new_children.append(el)
                i += 1
                continue
            fill = _effective_prop(el, "fill", parents, None)
            if not _is_solid_paint(fill):
                new_children.append(el)
                i += 1
                continue
            assert fill is not None
            fill_key = fill.strip().lower()
            run: list[ET.Element] = [el]
            j = i + 1
            while j < len(children):
                nxt = children[j]
                nxt_tag = localname(nxt.tag)
                if nxt_tag in _NON_PAINTING_TAGS:
                    break
                if nxt_tag not in DRAWING_TAGS or not set(nxt.attrib).issubset(_REGROUP_SAFE_ATTRS):
                    break
                nxt_fill = _effective_prop(nxt, "fill", parents, None)
                if not _is_solid_paint(nxt_fill) or nxt_fill.strip().lower() != fill_key:  # type: ignore[union-attr]
                    break
                run.append(nxt)
                j += 1
            if len(run) >= 2:
                group = ET.Element("g", {"fill": fill.strip()})
                for member in run:
                    member.attrib.pop("fill", None)
                    group.append(member)
                new_children.append(group)
                groups_created += 1
            else:
                new_children.extend(run)
            i = j

        if groups_created:
            for child in list(root):
                root.remove(child)
            for child in new_children:
                root.append(child)
    elif mode == "semantic":
        ungrouped = [c for c in list(root) if localname(c.tag) in DRAWING_TAGS]
        if len(ungrouped) >= 2:
            label = readable_name(root) or "layer"
            group = ET.Element("g", {"id": label})
            insert_idx = list(root).index(ungrouped[0])
            for member in ungrouped:
                root.remove(member)
                group.append(member)
            root.insert(insert_idx, group)
            groups_created = 1

    changes = [f"Created {groups_created} {mode} group(s)"] if groups_created else []
    return _finalize(svg, root, changes, {"groups_created": groups_created})
