"""Centripetal Catmull–Rom → cubic Bézier conversion.

Local knot spacing uses the square root of chord length (α = 0.5), which
shortens handles around sharp turns. Adjacent segments share equal tangents at
every interior knot, including the closure of a closed chain (C1 continuity).
"""

from __future__ import annotations

import math
from typing import Iterable

Point = tuple[float, float]


def fmt(value: float) -> str:
    """Stable, locale-independent formatting with no trailing zeros."""
    text = f"{value:.4f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _distance(a: Point, b: Point) -> float:
    return max(math.hypot(b[0] - a[0], b[1] - a[1]), 1e-6)


def bezier_segments(
    points: Iterable[Point], tension: float = 0.5, closed: bool = False
) -> list[tuple[Point, Point, Point, Point]]:
    """Return (start, control1, control2, end) for every cubic segment."""
    chain = [(float(x), float(y)) for x, y in points]
    if len(chain) < 2:
        return []
    if closed:
        # Wrap neighbours explicitly; duplicating the endpoint alone creates a
        # cusp at closure because the incoming and outgoing tangents disagree.
        unique = chain[:-1] if len(chain) > 2 and chain[0] == chain[-1] else chain
        if len(unique) < 3:
            return []
        extended: list[Point] = [unique[-1], *unique, unique[0], unique[1]]
        count = len(unique)
    else:
        extended = [chain[0], *chain, chain[-1]]
        count = len(chain) - 1

    handle = 1.0 / (6.0 * tension)
    result: list[tuple[Point, Point, Point, Point]] = []
    for index in range(count):
        p0, p1, p2, p3 = extended[index : index + 4]
        d01 = math.sqrt(_distance(p0, p1))
        d12 = math.sqrt(_distance(p1, p2))
        d23 = math.sqrt(_distance(p2, p3))
        t00, t10, t20, t30 = 0.0, d01, d01 + d12, d01 + d12 + d23
        span12 = t20 - t10
        slope1 = ((p2[0] - p0[0]) / (t20 - t00), (p2[1] - p0[1]) / (t20 - t00))
        slope2 = ((p3[0] - p1[0]) / (t30 - t10), (p3[1] - p1[1]) / (t30 - t10))
        dx1, dy1 = slope1[0] * span12 * handle, slope1[1] * span12 * handle
        dx2, dy2 = slope2[0] * span12 * handle, slope2[1] * span12 * handle
        # Clamp handle magnitude along the same tangent direction so uneven knot
        # spacing never causes overshoots or loops while preserving C1 continuity.
        chord = _distance(p1, p2)
        max_arm = chord * 0.45
        len1 = math.hypot(dx1, dy1)
        if len1 > max_arm:
            scale1 = max_arm / len1
            dx1, dy1 = dx1 * scale1, dy1 * scale1
        len2 = math.hypot(dx2, dy2)
        if len2 > max_arm:
            scale2 = max_arm / len2
            dx2, dy2 = dx2 * scale2, dy2 * scale2
        c1 = (p1[0] + dx1, p1[1] + dy1)
        c2 = (p2[0] - dx2, p2[1] - dy2)
        result.append((p1, c1, c2, p2))
    return result


def catmull_rom_path(points: Iterable[Point], tension: float = 0.5, closed: bool = False) -> str:
    segments = bezier_segments(points, tension, closed)
    if not segments:
        return ""
    start = segments[0][0]
    parts = [f"M{fmt(start[0])},{fmt(start[1])}"]
    for _, c1, c2, end in segments:
        parts.append(
            "C" + " ".join(
                [
                    f"{fmt(c1[0])},{fmt(c1[1])}",
                    f"{fmt(c2[0])},{fmt(c2[1])}",
                    f"{fmt(end[0])},{fmt(end[1])}",
                ]
            )
        )
    if closed:
        parts.append("Z")
    return " ".join(parts)


__all__ = ["Point", "bezier_segments", "catmull_rom_path", "fmt"]
