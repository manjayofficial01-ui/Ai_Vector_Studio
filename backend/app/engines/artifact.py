"""Artifact measurement.

The sanitizer removes what is unsafe; it does not say what is *good*. This
module measures the properties the product promises about a published SVG
so they can be reported, enforced and tested instead of assumed:

- the actual visible palette (fills, strokes, gradient stops), with an
  explicit policy for transparency and unresolvable paints;
- geometry economy (elements, paths, nodes, primitives);
- gradient and transparency usage;
- true-vector status (no raster or embedded data survives).

Every number here is measured from the document. Nothing is inferred from
the request that produced it.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.engines.svg_security import localname, parse_xml

CERTIFICATE_SCHEMA = "vector-studio/artifact/1"

# ---------------------------------------------------------------------------
# Colour parsing
# ---------------------------------------------------------------------------

CSS_NAMED_COLOURS: dict[str, tuple[int, int, int]] = {
    "aliceblue": (240, 248, 255), "antiquewhite": (250, 235, 215), "aqua": (0, 255, 255),
    "aquamarine": (127, 255, 212), "azure": (240, 255, 255), "beige": (245, 245, 220),
    "bisque": (255, 228, 196), "black": (0, 0, 0), "blanchedalmond": (255, 235, 205),
    "blue": (0, 0, 255), "blueviolet": (138, 43, 226), "brown": (165, 42, 42),
    "burlywood": (222, 184, 135), "cadetblue": (95, 158, 160), "chartreuse": (127, 255, 0),
    "chocolate": (210, 105, 30), "coral": (255, 127, 80), "cornflowerblue": (100, 149, 237),
    "cornsilk": (255, 248, 220), "crimson": (220, 20, 60), "cyan": (0, 255, 255),
    "darkblue": (0, 0, 139), "darkcyan": (0, 139, 139), "darkgoldenrod": (184, 134, 11),
    "darkgray": (169, 169, 169), "darkgreen": (0, 100, 0), "darkgrey": (169, 169, 169),
    "darkkhaki": (189, 183, 107), "darkmagenta": (139, 0, 139), "darkolivegreen": (85, 107, 47),
    "darkorange": (255, 140, 0), "orchid": (218, 112, 214), "darkred": (139, 0, 0),
    "darksalmon": (233, 150, 122), "darkseagreen": (143, 188, 143), "darkslateblue": (72, 61, 139),
    "darkslategray": (47, 79, 79), "darkslategrey": (47, 79, 79), "darkturquoise": (0, 206, 209),
    "darkviolet": (148, 0, 211), "deeppink": (255, 20, 147), "deepskyblue": (0, 191, 255),
    "dimgray": (105, 105, 105), "dimgrey": (105, 105, 105), "dodgerblue": (30, 144, 255),
    "firebrick": (178, 34, 34), "floralwhite": (255, 250, 240), "forestgreen": (34, 139, 34),
    "fuchsia": (255, 0, 255), "gainsboro": (220, 220, 220), "ghostwhite": (248, 248, 255),
    "gold": (255, 215, 0), "goldenrod": (218, 165, 32), "gray": (128, 128, 128),
    "green": (0, 128, 0), "greenyellow": (173, 255, 47), "grey": (128, 128, 128),
    "honeydew": (240, 255, 240), "hotpink": (255, 105, 180), "indianred": (205, 92, 92),
    "indigo": (75, 0, 130), "ivory": (255, 255, 240), "khaki": (240, 230, 140),
    "lavender": (230, 230, 250), "lavenderblush": (255, 240, 245), "lawngreen": (124, 252, 0),
    "lemonchiffon": (255, 250, 205), "lightblue": (173, 216, 230), "lightcoral": (240, 128, 128),
    "lightcyan": (224, 255, 255), "lightgoldenrodyellow": (250, 250, 210), "lightgray": (211, 211, 211),
    "lightgreen": (144, 238, 144), "lightgrey": (211, 211, 211), "lightpink": (255, 182, 193),
    "lightsalmon": (255, 160, 122), "lightseagreen": (32, 178, 170), "lightskyblue": (135, 206, 250),
    "lightslategray": (119, 136, 153), "lightslategrey": (119, 136, 153), "lightsteelblue": (176, 196, 222),
    "lightyellow": (255, 255, 224), "lime": (0, 255, 0), "limegreen": (50, 205, 50),
    "linen": (250, 240, 230), "magenta": (255, 0, 255), "maroon": (128, 0, 0),
    "mediumaquamarine": (102, 205, 170), "mediumblue": (0, 0, 205), "mediumorchid": (186, 85, 211),
    "mediumpurple": (147, 112, 219), "mediumseagreen": (60, 179, 113), "mediumslateblue": (123, 104, 238),
    "mediumspringgreen": (0, 250, 154), "mediumturquoise": (72, 209, 204), "mediumvioletred": (199, 21, 133),
    "midnightblue": (25, 25, 112), "mintcream": (245, 255, 250), "mistyrose": (255, 228, 225),
    "moccasin": (255, 228, 181), "navajowhite": (255, 222, 173), "navy": (0, 0, 128),
    "oldlace": (253, 245, 230), "olive": (128, 128, 0), "olivedrab": (107, 142, 35),
    "orange": (255, 165, 0), "orangered": (255, 69, 0), "orchid": (218, 112, 214),
    "palegoldenrod": (238, 232, 170), "palegreen": (152, 251, 152), "paleturquoise": (175, 238, 238),
    "palevioletred": (219, 112, 147), "papayawhip": (255, 239, 213), "peachpuff": (255, 218, 185),
    "peru": (205, 133, 63), "pink": (255, 192, 203), "plum": (221, 160, 221),
    "powderblue": (176, 224, 230), "purple": (128, 0, 128), "rebeccapurple": (102, 51, 153),
    "red": (255, 0, 0), "rosybrown": (188, 143, 143), "royalblue": (65, 105, 225),
    "saddlebrown": (139, 69, 19), "salmon": (250, 128, 114), "sandybrown": (244, 164, 96),
    "seagreen": (46, 139, 87), "seashell": (255, 245, 238), "sienna": (160, 82, 45),
    "silver": (192, 192, 192), "skyblue": (135, 206, 235), "slateblue": (106, 90, 205),
    "slategray": (112, 128, 144), "slategrey": (112, 128, 144), "snow": (255, 250, 250),
    "springgreen": (0, 255, 127), "steelblue": (70, 130, 180), "tan": (210, 180, 140),
    "teal": (0, 128, 128), "thistle": (216, 191, 216), "tomato": (255, 99, 71),
    "turquoise": (64, 224, 208), "violet": (238, 130, 238), "wheat": (245, 222, 179),
    "white": (255, 255, 255), "whitesmoke": (245, 245, 245), "yellow": (255, 255, 0),
    "yellowgreen": (154, 205, 50),
}

_HEX = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$", re.IGNORECASE)
_FUNC = re.compile(r"^(rgb|rgba|hsl|hsla)\(\s*(.*?)\s*\)$", re.IGNORECASE)
_NUM = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?%?")


class Paint(BaseModel):
    """A parsed paint value. ``kind`` is what the value *is*; ``rgba`` is set only for colours."""

    kind: str  # color | none | transparent | paint-server | current | unresolvable
    rgba: tuple[int, int, int, int] | None = None
    ref: str | None = None
    raw: str = ""


def _clamp(value: float) -> int:
    return max(0, min(255, int(round(value))))


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    h = (h % 360) / 360.0
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((h * 6) % 2 - 1))
    m = l - c / 2
    r, g, b = (
        (c, x, 0) if h < 1 / 6 else (x, c, 0) if h < 2 / 6 else (0, c, x) if h < 3 / 6
        else (0, x, c) if h < 4 / 6 else (x, 0, c) if h < 5 / 6 else (c, 0, x)
    )
    return _clamp((r + m) * 255), _clamp((g + m) * 255), _clamp((b + m) * 255)


def _channel(token: str, scale: float = 255.0) -> float:
    token = token.strip()
    if token.endswith("%"):
        return float(token[:-1]) / 100.0 * scale
    return float(token)


def parse_paint(value: str | None) -> Paint:
    """Parse an SVG/CSS paint value into a normalised :class:`Paint`."""
    raw = (value or "").strip()
    if not raw:
        return Paint(kind="unresolvable", raw=raw)
    lowered = raw.lower()
    if lowered == "none":
        return Paint(kind="none", raw=raw)
    if lowered == "transparent":
        return Paint(kind="transparent", raw=raw, rgba=(0, 0, 0, 0))
    if lowered == "currentcolor":
        return Paint(kind="current", raw=raw)
    if lowered.startswith("url(") or lowered.startswith("context-") or lowered == "inherit":
        kind = "paint-server" if lowered.startswith("url(") else "unresolvable"
        ref = None
        if kind == "paint-server":
            match = re.search(r"#([^)'\"]+)", raw)
            ref = match.group(1) if match else None
        return Paint(kind=kind, raw=raw, ref=ref)
    if _HEX.match(raw):
        digits = raw[1:]
        if len(digits) in (3, 4):
            digits = "".join(ch * 2 for ch in digits)
        r, g, b = int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
        a = int(digits[6:8], 16) if len(digits) == 8 else 255
        return Paint(kind="color", rgba=(r, g, b, a), raw=raw)
    func = _FUNC.match(raw)
    if func:
        name = func.group(1).lower()
        parts = [p for p in re.split(r"[,\s/]+", func.group(2).strip()) if p]
        try:
            if name in ("rgb", "rgba"):
                channels = [_channel(p, 255.0) for p in parts[:3]]
                alpha = _channel(parts[3], 1.0) if len(parts) > 3 else 1.0
                return Paint(kind="color", rgba=(_clamp(channels[0]), _clamp(channels[1]), _clamp(channels[2]), _clamp(alpha * 255)), raw=raw)
            if name in ("hsl", "hsla"):
                h = float(re.sub(r"(deg|grad|rad|turn)$", "", parts[0])) or 0.0
                s = _channel(parts[1], 1.0)
                l = _channel(parts[2], 1.0)
                alpha = _channel(parts[3], 1.0) if len(parts) > 3 else 1.0
                r, g, b = _hsl_to_rgb(h, s, l)
                return Paint(kind="color", rgba=(r, g, b, _clamp(alpha * 255)), raw=raw)
        except (ValueError, IndexError):
            return Paint(kind="unresolvable", raw=raw)
    if lowered in CSS_NAMED_COLOURS:
        r, g, b = CSS_NAMED_COLOURS[lowered]
        return Paint(kind="color", rgba=(r, g, b, 255), raw=raw)
    return Paint(kind="unresolvable", raw=raw)


def hex_colour(rgba: tuple[int, int, int, int]) -> str:
    r, g, b, a = rgba
    return f"#{r:02x}{g:02x}{b:02x}" if a == 255 else f"#{r:02x}{g:02x}{b:02x}{a:02x}"


# ---------------------------------------------------------------------------
# Lab colour science (sRGB, D65) for perceptual distance
# ---------------------------------------------------------------------------


def _srgb_to_linear(c: int) -> float:
    value = c / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047
    y = (r * 0.2126729 + g * 0.7151522 + b * 0.0721750) / 1.00000
    z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883

    def pivot(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = pivot(x), pivot(y), pivot(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """CIE76 colour difference. ~2.3 is the just-noticeable difference."""
    la, lb = rgb_to_lab(a), rgb_to_lab(b)
    return ((la[0] - lb[0]) ** 2 + (la[1] - lb[1]) ** 2 + (la[2] - lb[2]) ** 2) ** 0.5


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

GRAPHIC_ELEMENTS = frozenset(
    {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "textPath", "use"}
)
PRIMITIVES = frozenset({"rect", "circle", "ellipse", "line", "polyline", "polygon"})
PATH_NODES = re.compile(r"[MmLlHhVvCcSsQqTtAa]")
POINTS_PAIR = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def count_path_nodes(d: str) -> int:
    """On-curve anchor count. ``Z`` closes a subpath and is not a node."""
    return len(PATH_NODES.findall(d or ""))


def _element_nodes(tag: str, element: ET.Element) -> int:
    if tag == "path":
        return count_path_nodes(element.get("d", ""))
    if tag in {"rect", "circle", "ellipse"}:
        return 4
    if tag == "line":
        return 2
    if tag in {"polyline", "polygon"}:
        return len(POINTS_PAIR.findall(element.get("points", ""))) // 2
    if tag in {"text", "tspan", "textPath", "use"}:
        return 1
    return 0


# ---------------------------------------------------------------------------
# Paint collection with inheritance
# ---------------------------------------------------------------------------


@dataclass
class PaintUse:
    rgba: tuple[int, int, int, int]
    role: str  # fill | stroke | stop
    hex: str = ""


def _style_declarations(style: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for declaration in (style or "").split(";"):
        if ":" not in declaration:
            continue
        key, _, value = declaration.partition(":")
        key = key.strip().lower()
        if key:
            out[key] = value.strip()
    return out


def _number(value: str | None, default: float) -> float:
    try:
        return float(str(value).strip().removesuffix("%")) if value not in (None, "") else default
    except ValueError:
        return default


def collect_paints(root: ET.Element) -> tuple[list[PaintUse], dict[str, int]]:
    """Walk the tree resolving inherited fill/stroke/currentColor and collect every visible paint."""
    uses: list[PaintUse] = []
    stats = {"unresolvable": 0, "paint_servers": 0, "translucent": 0}

    def resolve(value: str | None, current: str | None) -> Paint:
        paint = parse_paint(value)
        if paint.kind == "current":
            if current is None:
                return Paint(kind="color", rgba=(0, 0, 0, 255), raw="currentColor")
            fallback = parse_paint(current)
            if fallback.kind == "color":
                return Paint(kind="color", rgba=fallback.rgba, raw="currentColor")
        return paint

    def walk(element: ET.Element, fill: str | None, stroke: str | None, current: str | None, in_defs: bool) -> None:
        tag = localname(element.tag)
        style = _style_declarations(element.get("style"))
        fill_attr = element.get("fill", style.get("fill", fill))
        stroke_attr = element.get("stroke", style.get("stroke", stroke))
        current_attr = element.get("color", style.get("color", current))
        child_defs = in_defs or tag == "defs"

        for role, value in (("fill", fill_attr), ("stroke", stroke_attr)):
            if value is None:
                continue
            paint = resolve(value, current_attr)
            if paint.kind == "color":
                # Only graphic elements are painted. A fill on a container is
                # visible solely through its children, which inherit it and are
                # counted on their own visit.
                if tag not in GRAPHIC_ELEMENTS:
                    continue
                # A line has no fillable area: the SVG default fill must not
                # introduce a phantom colour into the measured palette.
                if role == "fill" and tag == "line":
                    continue
                if role == "stroke" and _number(element.get("stroke-width", style.get("stroke-width")), 1.0) == 0:
                    continue
                if paint.rgba[3] == 0:
                    continue
                uses.append(PaintUse(rgba=paint.rgba, role=role, hex=hex_colour(paint.rgba)))
                if paint.rgba[3] < 255:
                    stats["translucent"] += 1
            elif paint.kind == "paint-server":
                stats["paint_servers"] += 1
            elif paint.kind == "unresolvable":
                stats["unresolvable"] += 1

        if tag == "stop":
            stop = resolve(element.get("stop-color", style.get("stop-color", "#000000")), current_attr)
            if stop.kind == "color" and stop.rgba[3] > 0:
                effective_alpha = int(round(stop.rgba[3] * _number(element.get("stop-opacity", style.get("stop-opacity")), 1.0)))
                if effective_alpha > 0:
                    uses.append(
                        PaintUse(rgba=(*stop.rgba[:3], effective_alpha), role="stop", hex=hex_colour((*stop.rgba[:3], effective_alpha)))
                    )
                    if effective_alpha < 255:
                        stats["translucent"] += 1

        for child in element:
            walk(child, fill_attr, stroke_attr, current_attr, child_defs)

    walk(root, "#000000", "none", None, False)
    return uses, stats


# ---------------------------------------------------------------------------
# Certificate
# ---------------------------------------------------------------------------


class ColorReport(BaseModel):
    actual: int
    opaque: int
    translucent: int
    palette: list[dict[str, Any]] = Field(default_factory=list)  # [{hex, uses, roles}]
    unresolvable_paints: int = 0
    policy: str = "counts-translucent"


class GeometryReport(BaseModel):
    elements: int
    groups: int
    paths: int
    nodes: int
    primitives: int
    text: int
    path_commands: int = 0


class EffectsReport(BaseModel):
    gradients: int
    stops: int
    masks: int
    clip_paths: int
    patterns: int
    filters: int
    translucent_elements: int
    paint_servers_used: int


class VectorReport(BaseModel):
    true_vector: bool
    raster_images: int
    embedded_data: int


class OptimizationReport(BaseModel):
    preset: str
    before_nodes: int
    after_nodes: int
    before_bytes: int
    after_bytes: int
    changes: list[str] = Field(default_factory=list)


class PaletteReport(BaseModel):
    requested: int | None
    mode: str
    before: int
    after: int
    before_opaque: int
    after_opaque: int
    after_actual: int = 0  # RGBA keys after enforcement; > after_opaque when alpha tints survive
    merged: list[dict[str, Any]] = Field(default_factory=list)
    collapsed_gradients: int
    redundant_boundaries: int
    mean_delta_e: float
    max_delta_e: float
    divergence: str | None


class FidelityReport(BaseModel):
    method: str
    palette_delta_e_mean: float
    reference_colors: int
    note: str


class ArtifactCertificate(BaseModel):
    # Serialised as "schema"; the Python attribute avoids shadowing BaseModel.schema.
    schema_version: str = Field(default=CERTIFICATE_SCHEMA, alias="schema")
    size_bytes: int
    colors: ColorReport
    geometry: GeometryReport
    effects: EffectsReport
    vector: VectorReport
    optimization: OptimizationReport | None = None
    palette: PaletteReport | None = None
    fidelity: FidelityReport | None = None
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Measurement
# ---------------------------------------------------------------------------

NON_GRAPHIC = frozenset({"metadata", "title", "desc"})


def measure(svg: str) -> ArtifactCertificate:
    """Measure an SVG document. Accepts sanitized or unsanitized text; never raises on content."""
    root = parse_xml(svg)
    size_bytes = len(svg.encode("utf-8"))

    tags = Counter(localname(e.tag) for e in root.iter())
    elements = sum(count for tag, count in tags.items() if tag not in NON_GRAPHIC)
    nodes = sum(_element_nodes(localname(e.tag), e) for e in root.iter())
    path_commands = sum(count_path_nodes(e.get("d", "")) for e in root.iter() if localname(e.tag) == "path")

    paints, paint_stats = collect_paints(root)
    opaque: Counter[tuple[int, ...]] = Counter()
    translucent: Counter[tuple[int, ...]] = Counter()
    roles: dict[tuple[int, ...], set[str]] = {}
    for use in paints:
        key: tuple[int, ...] = use.rgba
        (opaque if use.rgba[3] == 255 else translucent)[key] += 1
        roles.setdefault(key, set()).add(use.role)
    palette_entries = [
        {"hex": hex_colour(k), "uses": c, "roles": sorted(roles.get(k, set()))}  # type: ignore[arg-type]
        for k, c in sorted(opaque.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    palette_entries += [
        {"hex": hex_colour(k), "uses": c, "roles": sorted(roles.get(k, set())), "translucent": True}  # type: ignore[arg-type]
        for k, c in sorted(translucent.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    translucent_elements = 0
    for element in root.iter():
        style = _style_declarations(element.get("style"))
        if 0 < _number(element.get("opacity", style.get("opacity")), 1.0) < 1:
            translucent_elements += 1
        elif 0 < _number(element.get("fill-opacity", style.get("fill-opacity")), 1.0) < 1:
            translucent_elements += 1
        elif 0 < _number(element.get("stroke-opacity", style.get("stroke-opacity")), 1.0) < 1:
            translucent_elements += 1

    raster_images = sum(1 for e in root.iter() if localname(e.tag) == "image")
    embedded_data = 0
    for element in root.iter():
        for value in element.attrib.values():
            if "data:" in value or "@font-face" in value:
                embedded_data += 1

    return ArtifactCertificate(
        size_bytes=size_bytes,
        colors=ColorReport(
            actual=len(opaque) + len(translucent),
            opaque=len(opaque),
            translucent=len(translucent),
            palette=palette_entries,
            unresolvable_paints=paint_stats["unresolvable"],
        ),
        geometry=GeometryReport(
            elements=elements,
            groups=tags.get("g", 0),
            paths=tags.get("path", 0),
            nodes=nodes,
            primitives=sum(tags.get(t, 0) for t in PRIMITIVES),
            text=tags.get("text", 0),
            path_commands=path_commands,
        ),
        effects=EffectsReport(
            gradients=tags.get("linearGradient", 0) + tags.get("radialGradient", 0),
            stops=tags.get("stop", 0),
            masks=tags.get("mask", 0),
            clip_paths=tags.get("clipPath", 0),
            patterns=tags.get("pattern", 0),
            filters=sum(count for tag, count in tags.items() if tag.startswith("fe")),
            translucent_elements=translucent_elements + paint_stats["translucent"],
            paint_servers_used=paint_stats["paint_servers"],
        ),
        vector=VectorReport(
            true_vector=raster_images == 0 and embedded_data == 0,
            raster_images=raster_images,
            embedded_data=embedded_data,
        ),
    )


def measure_with_fidelity(svg: str, reference_path: str | None) -> ArtifactCertificate:
    """Measure and, when a reference image is available, compute palette fidelity to it."""
    certificate = measure(svg)
    if reference_path:
        try:
            certificate.fidelity = reference_palette_distance(reference_path, certificate)
        except Exception as exc:  # the reference is optional context; never fail a measurement
            certificate.warnings.append(f"Reference fidelity not computed: {type(exc).__name__}")
    return certificate


def reference_palette_distance(reference_path: str, certificate: ArtifactCertificate) -> FidelityReport:
    """Frequency-weighted mean ΔE from the reference's dominant colours to the artifact palette.

    Descriptive only: it says how far the artifact's colours sit from the
    reference's dominant colours, not whether the shapes are right.
    """
    from PIL import Image

    image = Image.open(reference_path).convert("RGB")
    image.thumbnail((256, 256))
    quantised = image.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = quantised.getpalette()[: 8 * 3]
    counts = sorted(quantised.getcolors(), reverse=True)
    artifact = [
        (int(entry["hex"][1:3], 16), int(entry["hex"][3:5], 16), int(entry["hex"][5:7], 16))
        for entry in certificate.colors.palette
    ]
    if not artifact:
        return FidelityReport(method="palette-cie76", palette_delta_e_mean=0.0, reference_colors=0, note="Artifact has no colours")
    total = sum(count for count, _ in counts)
    weighted = 0.0
    for count, index in counts:
        rgb = tuple(palette[index * 3 : index * 3 + 3])
        nearest = min(delta_e(rgb, candidate) for candidate in artifact)  # type: ignore[arg-type]
        weighted += nearest * (count / total)
    return FidelityReport(
        method="palette-cie76",
        palette_delta_e_mean=round(weighted, 2),
        reference_colors=len(counts),
        note="Frequency-weighted distance from reference dominant colours to nearest artifact colour; descriptive, not a fidelity score.",
    )
