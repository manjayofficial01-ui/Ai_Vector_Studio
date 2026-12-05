"""Centreline tracing and kerf preparation for cut/score workflows.

The outline tracer produces closed contours around both sides of a stroke.
This module instead thins the ink mask to a one-pixel skeleton, walks the
skeleton graph into open/closed polylines, simplifies them, and emits
stroke-only SVG paths. Kerf is applied as a perpendicular offset in physical
units, so a laser/CNC operator gets a cut path rather than a picture of one.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.models.schemas import GenerationSettings

NEIGHBOURS = (
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1), (0, 1),
    (1, -1), (1, 0), (1, 1),
)


def _otsu_threshold(gray: np.ndarray) -> int:
    hist, _ = np.histogram(gray, bins=256, range=(0, 256))
    total = gray.size
    sum_total = float(np.dot(np.arange(256), hist))
    weight_bg = 0.0
    sum_bg = 0.0
    best = 127
    best_var = -1.0
    for threshold in range(256):
        weight_bg += hist[threshold]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += threshold * hist[threshold]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_total - sum_bg) / weight_fg
        variance = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if variance > best_var:
            best_var = variance
            best = threshold
    return best


def _zhang_suen(binary: np.ndarray) -> np.ndarray:
    image = binary.astype(np.uint8)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            padded = np.pad(image, 1)
            p2 = padded[:-2, 1:-1]
            p3 = padded[:-2, 2:]
            p4 = padded[1:-1, 2:]
            p5 = padded[2:, 2:]
            p6 = padded[2:, 1:-1]
            p7 = padded[2:, :-2]
            p8 = padded[1:-1, :-2]
            p9 = padded[:-2, :-2]
            neighbours = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            sequence = (p2, p3, p4, p5, p6, p7, p8, p9, p2)
            transitions = sum(
                ((sequence[index] == 0) & (sequence[index + 1] == 1)).astype(np.uint8)
                for index in range(8)
            )
            if step == 0:
                condition = (
                    (image == 1)
                    & (neighbours >= 2)
                    & (neighbours <= 6)
                    & (transitions == 1)
                    & ((p2 * p4 * p6) == 0)
                    & ((p4 * p6 * p8) == 0)
                )
            else:
                condition = (
                    (image == 1)
                    & (neighbours >= 2)
                    & (neighbours <= 6)
                    & (transitions == 1)
                    & ((p2 * p4 * p8) == 0)
                    & ((p2 * p6 * p8) == 0)
                )
            if condition.any():
                image[condition] = 0
                changed = True
    return image.astype(bool)


def _neighbours(point: tuple[int, int], pixels: set[tuple[int, int]]) -> list[tuple[int, int]]:
    row, col = point
    return [
        (row + dr, col + dc)
        for dr, dc in NEIGHBOURS
        if (row + dr, col + dc) in pixels
    ]


def _rdp(points: list[tuple[float, float]], epsilon: float) -> list[tuple[float, float]]:
    if len(points) <= 2:
        return points
    stack = [(0, len(points) - 1)]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue
        ax, ay = points[start]
        bx, by = points[end]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        best_index, best_distance = -1, -1.0
        for index in range(start + 1, end):
            px, py = points[index]
            distance = (
                abs((px - ax) * dy - (py - ay) * dx) / length
                if length > 1e-9
                else math.hypot(px - ax, py - ay)
            )
            if distance > best_distance:
                best_distance = distance
                best_index = index
        if best_distance > epsilon and best_index >= 0:
            keep[best_index] = True
            stack.append((start, best_index))
            stack.append((best_index, end))
    return [point for point, selected in zip(points, keep) if selected]


def _walk_skeleton(skeleton: np.ndarray) -> list[list[tuple[int, int]]]:
    pixels = {(int(row), int(col)) for row, col in np.argwhere(skeleton)}
    degree = {point: len(_neighbours(point, pixels)) for point in pixels}
    nodes = {point for point, count in degree.items() if count != 2}
    visited: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    paths: list[list[tuple[int, int]]] = []

    def edge(a: tuple[int, int], b: tuple[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
        return (a, b) if a <= b else (b, a)

    def walk(start: tuple[int, int], first: tuple[int, int]) -> list[tuple[int, int]]:
        path = [start]
        previous, current = start, first
        visited.add(edge(previous, current))
        while True:
            path.append(current)
            if current in nodes and current != start:
                break
            options = [
                candidate
                for candidate in _neighbours(current, pixels)
                if candidate != previous and edge(current, candidate) not in visited
            ]
            if not options:
                break
            previous, current = current, options[0]
            visited.add(edge(previous, current))
        return path

    for node in sorted(nodes):
        for neighbour in _neighbours(node, pixels):
            if edge(node, neighbour) not in visited:
                path = walk(node, neighbour)
                if len(path) >= 3:
                    paths.append(path)

    # Closed loops with no endpoint/junction.
    for point in sorted(pixels):
        if all(edge(point, neighbour) in visited for neighbour in _neighbours(point, pixels)):
            continue
        for neighbour in _neighbours(point, pixels):
            if edge(point, neighbour) not in visited:
                path = walk(point, neighbour)
                if len(path) >= 3:
                    paths.append(path)
    return paths


def _offset(points: list[tuple[float, float]], distance: float, closed: bool) -> list[tuple[float, float]]:
    if abs(distance) < 1e-9 or len(points) < 2:
        return points
    count = len(points)
    normals: list[tuple[float, float]] = []
    for index in range(count if closed else count - 1):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % count]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        normals.append((-dy / length, dx / length))
    shifted: list[tuple[float, float]] = []
    for index, (x, y) in enumerate(points):
        if closed:
            first, second = normals[(index - 1) % count], normals[index % count]
        else:
            first = normals[max(0, index - 1)]
            second = normals[min(len(normals) - 1, index)]
        nx, ny = first[0] + second[0], first[1] + second[1]
        length = math.hypot(nx, ny) or 1.0
        shifted.append((x + nx / length * distance, y + ny / length * distance))
    return shifted


def _path_data(points: list[tuple[float, float]], closed: bool, precision: int = 2) -> str:
    if not points:
        return ""
    def fmt(value: float) -> str:
        rounded = round(value, precision)
        return str(int(rounded)) if rounded == int(rounded) else f"{rounded:.{precision}f}".rstrip("0").rstrip(".")

    data = f"M{fmt(points[0][0])},{fmt(points[0][1])}"
    for x, y in points[1:]:
        data += f" L{fmt(x)},{fmt(y)}"
    return data + (" Z" if closed else "")


def trace_centerline(image_path: str | Path, settings: GenerationSettings) -> str:
    with Image.open(image_path) as raw:
        oriented = ImageOps.exif_transpose(raw)
        oriented.load()
        original_width, original_height = oriented.size
        max_edge = 1200
        scale_down = min(1.0, max_edge / max(1, max(original_width, original_height)))
        work_width = max(8, round(original_width * scale_down))
        work_height = max(8, round(original_height * scale_down))
        rgba = oriented.convert("RGBA")
        alpha = np.asarray(rgba.getchannel("A"))
        gray = np.asarray(rgba.convert("L").resize((work_width, work_height), Image.Resampling.LANCZOS))
        if (alpha < 250).any():
            mask = np.asarray(
                Image.fromarray(alpha, mode="L").resize((work_width, work_height), Image.Resampling.NEAREST)
            ) >= 128
        else:
            threshold = _otsu_threshold(gray)
            mask = gray <= threshold

    skeleton = _zhang_suen(mask)
    paths = _walk_skeleton(skeleton)
    if not paths:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {original_width} {original_height}" '
            f'width="{original_width}" height="{original_height}"><g id="cut" data-cut="cut"/></svg>'
        )

    scale_x = original_width / work_width
    scale_y = original_height / work_height
    mm_per_pixel = 25.4 / 96.0
    offset_px = (settings.kerf_mm / 2.0) / mm_per_pixel if settings.kerf_mm else 0.0
    elements: list[str] = []
    for path in paths:
        closed = path[0] == path[-1] or (
            len(path) > 3 and math.hypot(path[0][0] - path[-1][0], path[0][1] - path[-1][1]) <= 1.5
        )
        points = [(float(col), float(row)) for row, col in path]
        points = _rdp(points, 0.85)
        if offset_px:
            points = _offset(points, offset_px, closed)
        data = _path_data(points, closed)
        if not data:
            continue
        elements.append(
            f'<path d="{data}" fill="none" stroke="#000000" stroke-width="{max(0.5, 1.0 * max(scale_x, scale_y)):.2f}" '
            f'data-cut="cut" data-kerf-mm="{settings.kerf_mm:g}" vector-effect="non-scaling-stroke"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {original_width} {original_height}" '
        f'width="{original_width}" height="{original_height}" role="img" aria-label="Centreline cut path">\n'
        f'  <g id="cut" data-cut="cut">\n    ' + "\n    ".join(elements) + "\n  </g>\n</svg>\n"
    )
