"""Deterministic palette enforcement on a published artifact.

The model is *asked* for a colour count through the prompt; this module
*guarantees* it. It rewrites paint declarations on an already-sanitized SVG
so the visible palette holds at most (or exactly) N entries, and reports
what it did: the count before and after, every merge, the perceptual cost
of each merge, how many gradients collapsed to flat fills, and how many
painted neighbours became visually identical.

Geometry is never touched. ``d``, ``points``, ``x``/``y``/``r`` and every
transform are left byte-for-byte identical, which is why node and path
counts cannot change under enforcement. The only acceptable cost is
colour shift, and it is measured and reported rather than hidden.

The function is pure: the same SVG, target and mode always produce the same
output and the same report.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.engines.artifact import hex_colour, parse_paint, rgb_to_lab
from app.engines.svg_security import localname, parse_xml, sanitize_svg

PAINT_KEYS = ("fill", "stroke", "stop-color")
GRAPHIC = frozenset(
    {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "textPath", "use"}
)


def _hex(rgba: tuple[int, int, int, int]) -> str:
    return hex_colour(rgba)


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = rgb_to_lab(a), rgb_to_lab(b)
    return ((la[0] - lb[0]) ** 2 + (la[1] - lb[1]) ** 2 + (la[2] - lb[2]) ** 2) ** 0.5


def _weighted_kmeans(
    items: list[tuple[tuple[float, float, float], float, tuple[int, ...]]],
    seeds: list[tuple[int, ...]],
    iterations: int = 12,
) -> list[tuple[int, ...]]:
    """Deterministic weighted Lloyd refinement in CIELAB.

    The median cut seeds the clusters; this step moves each representative to
    the member nearest its cluster's weighted mean until nothing changes.
    Representatives are always real colours from the source.
    """
    representatives = list(seeds)
    for _ in range(iterations):
        rep_lab = {r: rgb_to_lab(r[:3]) for r in representatives}  # type: ignore[arg-type]
        clusters: dict[tuple[int, ...], list[tuple[tuple[float, float, float], float, tuple[int, ...]]]] = {
            r: [] for r in representatives
        }
        for item in items:
            nearest = min(
                representatives,
                key=lambda r: (sum((item[0][a] - rep_lab[r][a]) ** 2 for a in range(3)), r),
            )
            clusters[nearest].append(item)
        moved: list[tuple[int, ...]] = []
        for representative in representatives:
            members = clusters[representative]
            if not members:
                continue
            total = sum(member[1] for member in members)
            mean = tuple(sum(member[0][axis] * member[1] for member in members) / total for axis in range(3))
            moved.append(
                min(members, key=lambda m: (sum((m[0][a] - mean[a]) ** 2 for a in range(3)), m[2]))[2]
            )
        moved = sorted(set(moved))
        if moved == sorted(set(representatives)):
            break
        representatives = moved
    return representatives


def _style_declarations(style: str | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for declaration in (style or "").split(";"):
        if ":" not in declaration:
            continue
        key, _, value = declaration.partition(":")
        key = key.strip()
        if key:
            out.append((key, value.strip()))
    return out


def _serialise_style(declarations: list[tuple[str, str]]) -> str:
    return ";".join(f"{k}:{v}" for k, v in declarations) + (";" if declarations else "")


@dataclass
class Declaration:
    element: ET.Element
    key: str  # fill | stroke | stop-color
    channel: str  # attr | style:<index>
    rgba: tuple[int, int, int, int]
    parent_id: str | None = None


@dataclass
class PaletteResult:
    svg: str
    changed: bool
    requested: int | None
    mode: str
    before_opaque: int
    after_opaque: int
    merged: list[dict[str, Any]] = field(default_factory=list)
    mean_delta_e: float = 0.0
    max_delta_e: float = 0.0
    collapsed_gradients: int = 0
    redundant_neighbours: int = 0
    divergence: str | None = None


# ---------------------------------------------------------------------------
# Collection
# ---------------------------------------------------------------------------


def _subtree_weight(element: ET.Element) -> int:
    count = 1 if localname(element.tag) in GRAPHIC else 0
    for child in element:
        count += _subtree_weight(child)
    return count


_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def _float(value: str | None, default: float = 0.0) -> float:
    try:
        return float(str(value)) if value not in (None, "") else default
    except ValueError:
        return default


def _approx_area(element: ET.Element) -> float:
    """Crude painted-area estimate used only to weight colour dominance.

    Exact area would require geometry evaluation; a bounding-box estimate is
    enough to stop a full-canvas background from losing to a thin stroke.
    """
    tag = localname(element.tag)
    if tag == "rect":
        return max(0.0, _float(element.get("width")) * _float(element.get("height")))
    if tag == "circle":
        return 3.14159 * _float(element.get("r")) ** 2
    if tag == "ellipse":
        return 3.14159 * _float(element.get("rx")) * _float(element.get("ry"))
    if tag == "line":
        xs = [_float(element.get(k)) for k in ("x1", "x2")]
        ys = [_float(element.get(k)) for k in ("y1", "y2")]
        return max(1.0, abs(xs[1] - xs[0]) * abs(ys[1] - ys[0]))
    if tag in {"polyline", "polygon"}:
        values = [_float(v) for v in _NUMBER.findall(element.get("points", ""))]
        xs, ys = values[0::2], values[1::2]
        if len(xs) < 2:
            return 1.0
        return max(1.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))
    if tag == "path":
        # Path data mixes commands and coordinates; a rough bbox of every
        # numeric token pair is adequate as a dominance weight.
        tokens = [float(t) for t in _NUMBER.findall(element.get("d", "")) if "e" not in t.lower()]
        xs, ys = tokens[0::2], tokens[1::2]
        if len(xs) < 2:
            return 1.0
        return max(1.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))
    if tag in {"text", "tspan"}:
        return 1.0
    return 1.0


def _painted_area(element: ET.Element) -> float:
    """Area an element actually paints: its own for graphic elements, its
    descendants' for containers that carry the paint."""
    if localname(element.tag) in GRAPHIC:
        return _approx_area(element)
    return sum(_approx_area(c) for c in element.iter() if localname(c.tag) in GRAPHIC)


def _declaration_weight(declaration: Declaration, gradient_area: dict[str, float]) -> float:
    """Dominance weight: painted area times the number of graphic elements it covers."""
    if localname(declaration.element.tag) == "stop":
        return max(1.0, gradient_area.get(declaration.parent_id or "", 1.0))
    return max(1.0, _painted_area(declaration.element))


def _gradient_areas(root: ET.Element) -> dict[str, float]:
    areas: dict[str, float] = {}
    for element in root.iter():
        for key in ("fill", "stroke"):
            match = re.fullmatch(r"\s*url\(\s*#([^)\s]+)\s*\)\s*", element.get(key, "") or "")
            if match:
                areas[match.group(1)] = max(areas.get(match.group(1), 0.0), _painted_area(element))
    return areas


def collect_declarations(root: ET.Element) -> list[Declaration]:
    """Every paint declaration a graphic element resolves to, including implicit fills.

    The measurer counts SVG's default black fill on elements that declare no
    fill. The quantiser must see the same key or its count promise would be
    about a different palette than the certificate reports.
    """
    found: list[Declaration] = []

    def visit(element: ET.Element, parent_id: str | None, inherited_fill: tuple[int, int, int, int] | None) -> None:
        tag = localname(element.tag)
        own_id = element.get("id")
        relevant = tag in GRAPHIC or tag in {"g", "svg", "stop"} or tag.endswith("Gradient")
        style_pairs = _style_declarations(element.get("style"))
        style_names = {name for name, _ in style_pairs}
        fill_specified = False
        effective_fill = inherited_fill

        def note(key: str, channel: str, value: str | None) -> None:
            nonlocal fill_specified, effective_fill
            if value is None:
                return
            if key == "stop-color" and _float(
                element.get("stop-opacity") or dict(style_pairs).get("stop-opacity"), 1.0
            ) <= 0:
                return
            paint = parse_paint(value)
            if key == "fill":
                fill_specified = True
                if paint.kind == "color" and paint.rgba is not None:
                    effective_fill = paint.rgba
                elif paint.kind == "current":
                    current = parse_paint(element.get("color") or dict(style_pairs).get("color"))
                    effective_fill = current.rgba if current.kind == "color" and current.rgba else None
                else:
                    # none/transparent/paint-server/unresolvable paint nothing
                    # that this measurer attributes to descended elements.
                    effective_fill = None
            if paint.kind == "color" and paint.rgba is not None and paint.rgba[3] > 0:
                found.append(Declaration(element, key, channel, paint.rgba, parent_id))

        if relevant:
            for key in PAINT_KEYS:
                # Match the measurer: a line has no fillable area.
                if key == "fill" and tag == "line":
                    continue
                note(key, "attr", element.get(key))
            for index, (name, value) in enumerate(style_pairs):
                if name == "fill" and tag == "line":
                    continue
                if name in PAINT_KEYS:
                    note(name, f"style:{index}", value)

            # A line has no fillable area. Skipping its inherited fill here
            # keeps the quantiser's palette identical to the measurer's:
            # otherwise SVG's implicit black becomes a phantom entry that no
            # attribute rewrite can ever remove.
            if tag in GRAPHIC and tag != "line" and not fill_specified and inherited_fill is not None:
                found.append(Declaration(element, "fill", "attr", inherited_fill, parent_id))
            if tag == "stop" and "stop-color" not in style_names and element.get("stop-color") is None:
                if _float(element.get("stop-opacity"), 1.0) > 0:
                    found.append(Declaration(element, "stop-color", "attr", (0, 0, 0, 255), parent_id))

        for child in element:
            visit(child, own_id, effective_fill)

    visit(root, None, (0, 0, 0, 255))
    return found


def _rewrite(declaration: Declaration, rgba: tuple[int, int, int, int]) -> None:
    if declaration.channel == "attr":
        declaration.element.set(declaration.key, _hex(rgba))
        return
    index = int(declaration.channel.split(":", 1)[1])
    declarations = _style_declarations(declaration.element.get("style"))
    if index < len(declarations) and declarations[index][0] == declaration.key:
        declarations[index] = (declaration.key, _hex(rgba))
        declaration.element.set("style", _serialise_style(declarations))


# ---------------------------------------------------------------------------
# Palette construction: weighted median cut in CIELAB
# ---------------------------------------------------------------------------


def _weighted_median_cut(
    items: list[tuple[tuple[float, float, float], float, tuple[int, ...]]], k: int
) -> list[tuple[int, ...]]:
    """items: (lab, weight, key). Deterministic: ties resolve by key order."""
    boxes: list[list[tuple[tuple[float, float, float], float, tuple[int, ...]]]] = [items]
    while len(boxes) < k:
        # Split the box with the largest range × weight along its widest Lab axis.
        best, best_score, best_axis = None, -1.0, 0
        for box in boxes:
            if len(box) < 2:
                continue
            total = sum(item[1] for item in box)
            for axis in range(3):
                values = [item[0][axis] for item in box]
                score = (max(values) - min(values)) * total
                if score > best_score + 1e-12:
                    best, best_score, best_axis = box, score, axis
        if best is None:
            break
        ordered = sorted(best, key=lambda item: (item[0][best_axis], item[2]))
        total = sum(item[1] for item in ordered)
        running, split = 0.0, 1
        for position, item in enumerate(ordered):
            running += item[1]
            if running * 2 >= total and 0 < position < len(ordered) - 1:
                split = position + 1
                break
        boxes.remove(best)
        boxes.append(ordered[:split])
        boxes.append(ordered[split:])
    representatives: list[tuple[int, ...]] = []
    for box in boxes:
        # Representative = the member nearest the weighted Lab mean: always a
        # colour that exists, biased toward what dominates the box, and stable
        # under ties on key order.
        total = sum(item[1] for item in box)
        mean = tuple(sum(item[0][axis] * item[1] for item in box) / total for axis in range(3))
        representatives.append(
            min(box, key=lambda item: (sum((item[0][a] - mean[a]) ** 2 for a in range(3)), item[2]))[2]
        )
    return sorted(set(representatives))


# ---------------------------------------------------------------------------
# Neighbour analysis (what the merge makes visually identical)
# ---------------------------------------------------------------------------


def _painted_sequence(root: ET.Element) -> list[tuple[int, int, int]]:
    """Effective fill of each graphic element in document (paint) order."""
    sequence: list[tuple[int, int, int]] = []

    def visit(element: ET.Element, inherited: tuple[int, int, int] | None) -> None:
        tag = localname(element.tag)
        style = dict(_style_declarations(element.get("style")))
        fill_value = element.get("fill", style.get("fill"))
        effective = inherited
        if fill_value is not None:
            paint = parse_paint(fill_value)
            if paint.kind == "color" and paint.rgba is not None:
                effective = paint.rgba[:3]
            elif paint.kind == "none" or paint.kind == "transparent":
                effective = None
        if tag in GRAPHIC and effective is not None:
            sequence.append(effective)
        for child in element:
            visit(child, effective)

    visit(root, (0, 0, 0))
    return sequence


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _visible_keys(root: ET.Element, strict: bool) -> set[tuple[int, ...]]:
    keys: set[tuple[int, ...]] = set()
    for declaration in collect_declarations(root):
        if declaration.rgba[3] == 0:
            continue
        keys.add(declaration.rgba if strict else declaration.rgba[:3])  # type: ignore[arg-type]
    return keys


def enforce_palette(
    svg: str,
    target: int | None,
    mode: str = "max",
    count_transparency: bool = False,
) -> PaletteResult:
    """Rewrite ``svg`` so its visible palette satisfies ``target`` under ``mode``.

    ``mode`` is ``max`` (never exceed N) or ``exact`` (exactly N where the
    content allows it). By default translucent paints are tints of their
    base colour: their RGB is mapped and their alpha is preserved, so
    transparency is never destroyed. With ``count_transparency`` the RGBA
    value is the palette key and a merge may normalise alpha to the
    representative's, which is the price of a strict count.
    """
    strict = bool(count_transparency)
    root = parse_xml(svg)
    declarations = collect_declarations(root)
    before_keys = _visible_keys(root, strict)
    before = len(before_keys)

    def unchanged(divergence: str | None = None) -> PaletteResult:
        return PaletteResult(svg, False, target, mode, before, before, divergence=divergence)

    if target is None or target < 1:
        return unchanged()
    if before <= target:
        if mode == "exact" and before < target:
            return unchanged("fewer-distinct-colors-than-requested")
        return unchanged()

    # Weight each distinct key by painted dominance (area × elements covered).
    gradient_area = _gradient_areas(root)
    distinct: Counter[tuple[int, ...]] = Counter()
    weights: Counter[tuple[int, ...]] = Counter()
    for declaration in declarations:
        rgba = declaration.rgba
        if rgba[3] == 0:
            continue
        key: tuple[int, ...] = rgba if strict else rgba[:3]  # type: ignore[misc]
        distinct[key] += 1
        weights[key] += _declaration_weight(declaration, gradient_area)

    items = [(rgb_to_lab(key[:3]), weights[key], key) for key in sorted(distinct)]  # type: ignore[arg-type]
    palette = _weighted_kmeans(items, _weighted_median_cut(items, target))

    def nearest(key: tuple[int, ...]) -> tuple[int, ...]:
        return min(palette, key=lambda p: (_distance(key[:3], p[:3]), p))  # type: ignore[arg-type]

    mapping = {key: nearest(key) for key in distinct}
    for declaration in declarations:
        rgba = declaration.rgba
        if rgba[3] == 0:
            continue
        key: tuple[int, ...] = rgba if strict else rgba[:3]  # type: ignore[misc]
        replacement = mapping.get(key, key)
        if strict:
            new_rgba = replacement if len(replacement) == 4 else (*replacement, 255)
        else:
            new_rgba = (*replacement[:3], rgba[3])
        if tuple(new_rgba) != tuple(rgba):
            _rewrite(declaration, tuple(new_rgba))  # type: ignore[arg-type]

    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return unchanged("rejected-by-sanitizer")
    output = checked.svg

    # Measure the outcome rather than trusting the arithmetic.
    after = len(_visible_keys(parse_xml(output), strict))

    merged = [
        {
            "from": _hex(key if len(key) == 4 else (*key, 255)),
            "to": _hex(replacement if len(replacement) == 4 else (*replacement, 255)),
            "uses": distinct[key],
            "deltaE": round(_distance(key[:3], replacement[:3]), 2),  # type: ignore[arg-type]
        }
        for key, replacement in sorted(mapping.items())
        if replacement != key
    ]
    total_uses = sum(distinct.values()) or 1
    mean_delta = sum(m["deltaE"] * m["uses"] for m in merged) / total_uses
    max_delta = max((m["deltaE"] for m in merged), default=0.0)

    divergence: str | None = None
    if after > target:
        divergence = "exceeds-target"
    elif mode == "exact" and after < target:
        divergence = "fewer-distinct-colors-than-requested"

    return PaletteResult(
        output,
        True,
        target,
        mode,
        before,
        after,
        merged=merged,
        mean_delta_e=round(mean_delta, 2),
        max_delta_e=round(max_delta, 2),
        collapsed_gradients=_collapsed_gradients(parse_xml(output)),
        redundant_neighbours=_newly_identical_neighbours(svg, output),
        divergence=divergence,
    )


def _collapsed_gradients(root: ET.Element) -> int:
    collapsed = 0
    for element in root.iter():
        tag = localname(element.tag)
        if tag not in {"linearGradient", "radialGradient"}:
            continue
        stops = [parse_paint(child.get("stop-color", "#000000")) for child in element if localname(child.tag) == "stop"]
        if len(stops) >= 2:
            colours = {s.rgba[:3] for s in stops if s.kind == "color" and s.rgba is not None}
            if len(colours) == 1:
                collapsed += 1
    return collapsed


def _newly_identical_neighbours(before: str, after: str) -> int:
    try:
        previous = _painted_sequence(parse_xml(before))
        current = _painted_sequence(parse_xml(after))
    except Exception:
        return 0
    if len(previous) != len(current):
        return 0
    count = 0
    for index in range(1, len(current)):
        if current[index] == current[index - 1] and previous[index] != previous[index - 1]:
            count += 1
    return count


@dataclass
class OutputModeResult:
    svg: str
    mode: str
    converted: int = 0
    divergence: str | None = None


def enforce_output_mode(
    svg: str,
    mode: str,
    threshold: float | None = None,
) -> OutputModeResult:
    """Deterministically convert every visible paint to grayscale or monochrome."""
    if mode not in {"grayscale", "monochrome"}:
        return OutputModeResult(svg=svg, mode=mode, converted=0)

    root = parse_xml(svg)
    declarations = collect_declarations(root)
    thresh = 0.5 if threshold is None else max(0.0, min(1.0, float(threshold)))
    converted = 0

    for declaration in declarations:
        r, g, b, a = declaration.rgba
        if a == 0:
            continue
        lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
        if mode == "grayscale":
            gray = max(0, min(255, int(round(lum * 255.0))))
            new_rgba = (gray, gray, gray, a)
        else:
            bw = 255 if lum >= thresh else 0
            new_rgba = (bw, bw, bw, a)
        if new_rgba != declaration.rgba:
            _rewrite(declaration, new_rgba)
            converted += 1

    if converted == 0:
        return OutputModeResult(svg=svg, mode=mode, converted=0)

    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return OutputModeResult(svg=svg, mode=mode, converted=0, divergence="rejected-by-sanitizer")
    return OutputModeResult(svg=checked.svg, mode=mode, converted=converted)


@dataclass
class BrandPaletteResult:
    svg: str
    target: list[str] = field(default_factory=list)
    snapped: int = 0
    remapped: int = 0
    unmatched: int = 0
    mean_delta_e: float = 0.0
    max_delta_e: float = 0.0
    divergence: str | None = None


def enforce_brand_palette(
    svg: str,
    target_palette: list[str],
    tolerance: float = 1.0,
    remap: dict[str, str] | None = None,
) -> BrandPaletteResult:
    """Snap paints to a supplied brand palette within ``tolerance`` and apply A->B remaps."""
    normalized_targets: list[str] = []
    target_rgbs: list[tuple[int, int, int]] = []
    for entry in target_palette or []:
        parsed = parse_paint(entry)
        if parsed.kind == "color" and parsed.rgba is not None:
            rgb = parsed.rgba[:3]
            normalized_targets.append(_hex((*rgb, 255)))
            target_rgbs.append(rgb)

    remap_rgbs: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    for src, dst in (remap or {}).items():
        p_src, p_dst = parse_paint(src), parse_paint(dst)
        if (
            p_src.kind == "color"
            and p_src.rgba is not None
            and p_dst.kind == "color"
            and p_dst.rgba is not None
        ):
            remap_rgbs[p_src.rgba[:3]] = p_dst.rgba[:3]

    if not target_rgbs and not remap_rgbs:
        return BrandPaletteResult(svg=svg, target=normalized_targets)

    max_de = float("inf") if tolerance >= 2.0 else max(0.0, float(tolerance)) * 50.0
    root = parse_xml(svg)
    declarations = collect_declarations(root)
    snapped = 0
    remapped = 0
    unmatched = 0
    deltas: list[float] = []

    for declaration in declarations:
        r, g, b, a = declaration.rgba
        if a == 0:
            continue
        rgb = (r, g, b)

        if rgb in remap_rgbs:
            dst_rgb = remap_rgbs[rgb]
            if dst_rgb != rgb:
                _rewrite(declaration, (*dst_rgb, a))
                remapped += 1
            continue

        if not target_rgbs:
            continue

        best_rgb = min(target_rgbs, key=lambda candidate: (_distance(rgb, candidate), candidate))
        best_de = _distance(rgb, best_rgb)
        if best_de == 0.0:
            continue
        if best_de <= max_de:
            _rewrite(declaration, (*best_rgb, a))
            snapped += 1
            deltas.append(best_de)
        else:
            unmatched += 1

    if snapped == 0 and remapped == 0:
        return BrandPaletteResult(
            svg=svg,
            target=normalized_targets,
            snapped=0,
            remapped=0,
            unmatched=unmatched,
        )

    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return BrandPaletteResult(
            svg=svg,
            target=normalized_targets,
            divergence="rejected-by-sanitizer",
        )

    mean_de = round(sum(deltas) / len(deltas), 2) if deltas else 0.0
    max_de_val = round(max(deltas), 2) if deltas else 0.0
    return BrandPaletteResult(
        svg=checked.svg,
        target=normalized_targets,
        snapped=snapped,
        remapped=remapped,
        unmatched=unmatched,
        mean_delta_e=mean_de,
        max_delta_e=max_de_val,
    )
