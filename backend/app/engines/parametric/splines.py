"""Centripetal Catmull–Rom → cubic Bézier conversion.

The conversion is a pure function of the projected landmark chain. With the
symmetric control handles used here, adjacent segments share equal and
opposite tangents at every interior knot (C1 continuity).
"""

from __future__ import annotations

from typing import Iterable

Point = tuple[float, float]


def fmt(value: float) -> str:
    """Stable, locale-independent formatting with no trailing zeros."""
    text = f"{value:.4f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def bezier_segments(
    points: Iterable[Point], tension: float = 0.5, closed: bool = False
) -> list[tuple[Point, Point, Point, Point]]:
    """Return (start, control1, control2, end) for every cubic segment."""
    chain = [(float(x), float(y)) for x, y in points]
    if len(chain) < 2:
        return []
    if closed:
        chain = chain + [chain[0]]
    extended: list[Point] = [chain[0], *chain, chain[-1]]
    scale = 1.0 / (6.0 * tension)
    result: list[tuple[Point, Point, Point, Point]] = []
    for index in range(len(chain) - 1):
        p0, p1, p2, p3 = extended[index : index + 4]
        c1 = (p1[0] + (p2[0] - p0[0]) * scale, p1[1] + (p2[1] - p0[1]) * scale)
        c2 = (p2[0] - (p3[0] - p1[0]) * scale, p2[1] - (p3[1] - p1[1]) * scale)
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
