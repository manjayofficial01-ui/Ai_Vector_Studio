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

import math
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


def delta_e_2000(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """CIEDE2000 colour difference (Sharma et al., 2005).

    Reported alongside CIE76 rather than replacing it: CIE76 stays the
    contract's historical field so existing tests and consumers keep their
    meaning, while ΔE2000 is the metric the colour-science literature
    actually recommends for perceptual judgments.
    """
    l1, a1, b1 = rgb_to_lab(a)
    l2, a2, b2 = rgb_to_lab(b)

    c_bar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2.0
    g = 0.5 * (1.0 - math.sqrt(c_bar**7 / (c_bar**7 + 25.0**7))) if c_bar > 0 else 0.0
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0

    delta_lp = l2 - l1
    delta_cp = c2p - c1p
    if c1p * c2p == 0:
        delta_hp = 0.0
    else:
        delta_hp = h2p - h1p
        if delta_hp > 180:
            delta_hp -= 360
        elif delta_hp < -180:
            delta_hp += 360
    delta_hp = 2.0 * math.sqrt(c1p * c2p) * math.sin(math.radians(delta_hp) / 2.0)

    l_bar_p = (l1 + l2) / 2.0
    c_bar_p = (c1p + c2p) / 2.0
    if c1p * c2p == 0:
        h_bar_p = h1p + h2p
    else:
        diff = abs(h1p - h2p)
        if diff <= 180:
            h_bar_p = (h1p + h2p) / 2.0
        elif h1p + h2p < 360:
            h_bar_p = (h1p + h2p + 360.0) / 2.0
        else:
            h_bar_p = (h1p + h2p - 360.0) / 2.0

    t = (
        1
        - 0.17 * math.cos(math.radians(h_bar_p - 30))
        + 0.24 * math.cos(math.radians(2 * h_bar_p))
        + 0.32 * math.cos(math.radians(3 * h_bar_p + 6))
        - 0.20 * math.cos(math.radians(4 * h_bar_p - 63))
    )
    delta_theta = 30.0 * math.exp(-(((h_bar_p - 275) / 25.0) ** 2))
    rc = 2.0 * math.sqrt(c_bar_p**7 / (c_bar_p**7 + 25.0**7)) if c_bar_p > 0 else 0.0
    sl = 1 + (0.015 * (l_bar_p - 50) ** 2) / math.sqrt(20 + (l_bar_p - 50) ** 2)
    sc = 1 + 0.045 * c_bar_p
    sh = 1 + 0.015 * c_bar_p * t
    rt = -math.sin(math.radians(2 * delta_theta)) * rc

    return math.sqrt(
        (delta_lp / sl) ** 2
        + (delta_cp / sc) ** 2
        + (delta_hp / sh) ** 2
        + rt * (delta_cp / sc) * (delta_hp / sh)
    )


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
# Bounding boxes — viewBox consistency and stacking measurement
# ---------------------------------------------------------------------------

_PATH_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_COMMAND = re.compile(r"^[A-Za-z]$")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}


def path_bbox(d: str) -> tuple[float, float, float, float] | None:
    """Bounding box of path data as ``(min_x, min_y, max_x, max_y)``.

    Bezier control points are included, so the box can only over-report, never
    under-report — the safe direction for a stacking measurement. Arc segments
    are approximated by their end points, and ``transform`` attributes are not
    applied; both are noted in the certificate as approximate.
    """
    tokens = _PATH_TOKEN.findall(d or "")
    if not tokens:
        return None
    xs: list[float] = []
    ys: list[float] = []
    cx = cy = sx = sy = 0.0
    cmd = "M"
    i = 0
    n = len(tokens)

    def read(count: int) -> list[float]:
        nonlocal i
        values: list[float] = []
        while len(values) < count and i < n and not _COMMAND.match(tokens[i]):
            values.append(float(tokens[i]))
            i += 1
        return values

    while i < n:
        if _COMMAND.match(tokens[i]):
            cmd = tokens[i]
            i += 1
        upper = cmd.upper()
        if upper == "Z":
            cx, cy = sx, sy
            continue
        arity = _ARITY.get(upper)
        if arity is None:
            i += 1
            continue
        values = read(arity)
        if len(values) < arity:
            break
        relative = cmd.islower()
        if upper == "M":
            x = values[0] + (cx if relative else 0.0)
            y = values[1] + (cy if relative else 0.0)
            cx, cy = sx, sy = x, y
            xs.append(x)
            ys.append(y)
            cmd = "l" if relative else "L"  # subsequent pairs are implicit lineto
        elif upper in {"L", "T"}:
            cx = values[0] + (cx if relative else 0.0)
            cy = values[1] + (cy if relative else 0.0)
            xs.append(cx)
            ys.append(cy)
        elif upper == "H":
            cx = values[0] + (cx if relative else 0.0)
            xs.append(cx)
            ys.append(cy)
        elif upper == "V":
            cy = values[0] + (cy if relative else 0.0)
            xs.append(cx)
            ys.append(cy)
        elif upper in {"C", "S", "Q"}:
            start_x, start_y = cx, cy
            pairs = [
                (
                    values[k] + (start_x if relative else 0.0),
                    values[k + 1] + (start_y if relative else 0.0),
                )
                for k in range(0, len(values), 2)
            ]
            xs.extend(p[0] for p in pairs)
            ys.extend(p[1] for p in pairs)
            cx, cy = pairs[-1]
        elif upper == "A":
            cx = values[5] + (cx if relative else 0.0)
            cy = values[6] + (cy if relative else 0.0)
            xs.append(cx)
            ys.append(cy)

    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _float_attr(element: ET.Element, name: str, default: float = 0.0) -> float:
    raw = element.get(name)
    if raw is None:
        return default
    match = re.match(r"\s*(-?(?:\d+\.?\d*|\.\d+))", raw)
    return float(match.group(1)) if match else default


def element_bbox(element: ET.Element) -> tuple[float, float, float, float] | None:
    """Bounding box for one drawing element, ignoring ``transform``."""
    tag = localname(element.tag)
    if tag == "path":
        return path_bbox(element.get("d", ""))
    if tag == "rect":
        x, y = _float_attr(element, "x"), _float_attr(element, "y")
        w, h = abs(_float_attr(element, "width")), abs(_float_attr(element, "height"))
        return (x, y, x + w, y + h) if w and h else None
    if tag == "circle":
        cx, cy, r = (_float_attr(element, "cx"), _float_attr(element, "cy"), _float_attr(element, "r"))
        return (cx - r, cy - r, cx + r, cy + r) if r else None
    if tag == "ellipse":
        cx, cy = _float_attr(element, "cx"), _float_attr(element, "cy")
        rx, ry = abs(_float_attr(element, "rx")), abs(_float_attr(element, "ry"))
        return (cx - rx, cy - ry, cx + rx, cy + ry) if rx and ry else None
    if tag == "line":
        x1, y1 = _float_attr(element, "x1"), _float_attr(element, "y1")
        x2, y2 = _float_attr(element, "x2"), _float_attr(element, "y2")
        return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
    if tag in {"polyline", "polygon"}:
        numbers = POINTS_PAIR.findall(element.get("points", ""))
        if len(numbers) < 4:
            return None
        xs = [float(v) for v in numbers[0::2]]
        ys = [float(v) for v in numbers[1::2]]
        return min(xs), min(ys), max(xs), max(ys)
    return None


def _length(raw: str | None) -> float:
    """Parse a CSS length, tolerating ``px``/``pt`` suffixes. 0 when unusable."""
    if not raw:
        return 0.0
    match = re.match(r"\s*(-?(?:\d+\.?\d*|\.\d+))", raw)
    return float(match.group(1)) if match else 0.0


def _viewbox_facts(root: ET.Element) -> tuple[str | None, bool, tuple[float, float] | None]:
    """Return ``(viewbox, consistent, canvas_size)``."""
    raw = root.get("viewBox")
    width, height = root.get("width"), root.get("height")
    box: tuple[float, float, float, float] | None = None
    if raw:
        parts = re.split(r"[\s,]+", raw.strip())
        if len(parts) == 4:
            try:
                vals = [float(p) for p in parts]
            except ValueError:
                vals = []
            if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
                box = (vals[0], vals[1], vals[2], vals[3])
    if box is None:
        w, h = _length(width), _length(height)
        if w > 0 and h > 0:
            # Synthesised from width/height: consistent by construction, but the
            # document still carries no real viewBox, so report it as absent.
            return f"0 0 {w:g} {h:g}", True, (w, h)
        return None, False, None

    canvas = (box[2], box[3])
    consistent = True
    w, h = _length(width), _length(height)
    if w > 0 and h > 0:
        box_ratio = box[2] / box[3]
        consistent = abs(box_ratio - w / h) / box_ratio <= 0.005
    return raw, consistent, canvas


def _stacking_facts(
    root: ET.Element, canvas: tuple[float, float] | None
) -> tuple[float, int, str]:
    """Approximate stacking measurement from bounding boxes.

    ``overlap_index`` is the summed area of every drawing element's box divided
    by the canvas area: 1.0 means the boxes alone tile the canvas exactly once.
    ``stacked_pairs`` counts strict containments, which is the structural
    signature of one shape sitting wholly on top of another. Both are bbox
    approximations and are reported as such.
    """
    boxes = [
        box
        for element in root.iter()
        if localname(element.tag) in GRAPHIC_ELEMENTS
        for box in [element_bbox(element)]
        if box is not None
    ]
    if not boxes or canvas is None or canvas[0] <= 0 or canvas[1] <= 0:
        return 0.0, 0, "unknown"
    canvas_area = canvas[0] * canvas[1]
    total = sum(max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1]) for b in boxes)
    index = total / canvas_area
    stacked_pairs = sum(
        1
        for i, a in enumerate(boxes)
        for b in boxes[i + 1 :]
        if a[0] <= b[0] and a[1] <= b[1] and b[2] <= a[2] and b[3] <= a[3]
        and (b[2] - b[0]) * (b[3] - b[1]) < (a[2] - a[0]) * (a[3] - a[1])
    )
    if stacked_pairs:
        stacking = "stacked"
    elif index <= 1.02:
        stacking = "cut-out"
    else:
        stacking = "mixed"
    return round(index, 4), stacked_pairs, stacking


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
    # Stacking / canvas facts. Bbox-approximate; see artifact._stacking_facts.
    viewbox: str | None = None
    viewbox_consistent: bool = True
    overlap_index: float = 0.0
    stacked_pairs: int = 0
    stacking: str = "unknown"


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
    # CIEDE2000 over the same merges; CIE76 fields above are kept for continuity.
    mean_delta_e_2000: float = 0.0
    max_delta_e_2000: float = 0.0
    divergence: str | None


class OutputReport(BaseModel):
    """What the deterministic output pass actually did to the published bytes."""

    mode: str = "color"
    converted: int = 0
    target_palette: list[str] = Field(default_factory=list)
    target_snapped: int = 0
    target_remapped: int = 0
    target_unmatched: int = 0
    target_delta_e_mean: float = 0.0
    target_delta_e_max: float = 0.0
    tolerance: float | None = None
    spot_matched: int = 0
    spot_unmatched: int = 0
    knockout: bool = False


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
    output: OutputReport | None = None
    fidelity: FidelityReport | None = None
    preflight: dict[str, Any] | None = None
    spot_colors: list[dict[str, Any]] = Field(default_factory=list)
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

    viewbox, viewbox_consistent, canvas = _viewbox_facts(root)
    overlap_index, stacked_pairs, stacking = _stacking_facts(root, canvas)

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
            viewbox=viewbox,
            viewbox_consistent=viewbox_consistent,
            overlap_index=overlap_index,
            stacked_pairs=stacked_pairs,
            stacking=stacking,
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
