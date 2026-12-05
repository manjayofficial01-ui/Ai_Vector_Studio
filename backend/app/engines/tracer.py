"""Pure NumPy/Pillow smooth cubic-Bezier raster-to-SVG vectorizer.

Produces clean, layered, aspect-accurate, true-vector SVG documents using
edge-preserving bilateral smoothing, perceptual color quantization,
connected-component speckle absorption, exact half-edge contour tracing, and
corner-preserving Catmull-Rom cubic Bezier curve fitting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from app.models.schemas import GenerationSettings


@dataclass(frozen=True)
class TraceConfig:
    max_edge: int
    colors: int
    bilateral_passes: int
    sigma_color: float
    min_area: int
    simplify_eps: float
    corner_angle_deg: float
    precision: int
    seam_stroke_px: float
    curve_policy: str = "auto"
    line_fit_tol_deg: float = 3.5


def _analyze_image_complexity(image: Image.Image) -> tuple[bool, int]:
    """Estimate whether an image is graphic/flat-art vs rich painterly/photo."""
    thumb = image.copy()
    thumb.thumbnail((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(thumb.convert("RGB"), dtype=np.int16)
    # Count quantized unique 5-bit color buckets as a fast richness signal.
    buckets = ((arr[:, :, 0] >> 3) << 10) | ((arr[:, :, 1] >> 3) << 5) | (arr[:, :, 2] >> 3)
    unique_buckets = int(np.unique(buckets).size)
    # Check flat-region fraction (pixels whose 4-neighbors differ by <= 3).
    dx = np.abs(arr[:, 1:, :] - arr[:, :-1, :]).max(axis=2)
    flat_ratio = float((dx <= 3).mean()) if dx.size else 0.5
    is_graphic = unique_buckets < 350 or flat_ratio > 0.72
    return is_graphic, unique_buckets


def _resolve_config(image: Image.Image, settings: GenerationSettings) -> TraceConfig:
    mode = settings.mode
    detail = settings.detail_preservation or "balanced"
    precision = settings.coordinate_precision if settings.coordinate_precision is not None else 2
    precision = max(0, min(6, int(precision)))

    if mode == "auto":
        is_graphic, _ = _analyze_image_complexity(image)
        mode = "illustration" if is_graphic else "photo"

    if mode == "precision":
        cfg = TraceConfig(
            max_edge=480,
            colors=28,
            bilateral_passes=3,
            sigma_color=24.0,
            min_area=12,
            simplify_eps=0.85,
            corner_angle_deg=44.0,
            precision=precision,
            seam_stroke_px=1.15,
        )
    elif mode == "illustration":
        cfg = TraceConfig(
            max_edge=420,
            colors=20,
            bilateral_passes=3,
            sigma_color=26.0,
            min_area=16,
            simplify_eps=1.0,
            corner_angle_deg=48.0,
            precision=precision,
            seam_stroke_px=1.15,
        )
    elif mode == "photo":
        cfg = TraceConfig(
            max_edge=480,
            colors=36,
            bilateral_passes=4,
            sigma_color=30.0,
            min_area=14,
            simplify_eps=0.9,
            corner_angle_deg=52.0,
            precision=precision,
            seam_stroke_px=1.2,
        )
    else:  # custom
        cfg = TraceConfig(
            max_edge=440,
            colors=28,
            bilateral_passes=3,
            sigma_color=26.0,
            min_area=14,
            simplify_eps=0.9,
            corner_angle_deg=48.0,
            precision=precision,
            seam_stroke_px=1.15,
        )

    if detail == "minimal":
        cfg = TraceConfig(
            max_edge=min(cfg.max_edge, 280),
            colors=min(cfg.colors, 14),
            bilateral_passes=max(cfg.bilateral_passes, 4),
            sigma_color=34.0,
            min_area=max(cfg.min_area, 26),
            simplify_eps=max(cfg.simplify_eps, 1.35),
            corner_angle_deg=cfg.corner_angle_deg,
            precision=cfg.precision,
            seam_stroke_px=cfg.seam_stroke_px,
        )
    elif detail == "maximum":
        cfg = TraceConfig(
            max_edge=max(cfg.max_edge, 540),
            colors=max(cfg.colors, 44),
            bilateral_passes=2,
            sigma_color=18.0,
            min_area=6,
            simplify_eps=min(cfg.simplify_eps, 0.72),
            corner_angle_deg=40.0,
            precision=cfg.precision,
            seam_stroke_px=cfg.seam_stroke_px,
        )

    if settings.color_simplification and settings.color_mode == "unlimited":
        cfg = TraceConfig(**{**cfg.__dict__, "colors": max(6, round(cfg.colors * 0.6))})

    cfg = _apply_vectorization_controls(cfg, settings)

    if settings.color_mode != "unlimited" and settings.color_count:
        # The artifact contract wins over every relative control above.
        cfg = TraceConfig(**{**cfg.__dict__, "colors": max(2, min(256, int(settings.color_count)))})

    return cfg


def _apply_vectorization_controls(cfg: TraceConfig, settings: GenerationSettings) -> TraceConfig:
    """Honour the 2026 competitive controls.

    ``shape_density`` (1-16) and ``color_variety`` (1-8) are RELATIVE scalars
    with a neutral midpoint, exactly as Ideogram documents them: 8 and 4 leave
    the profile untouched. ``curve_policy`` and ``line_fit_tolerance`` follow
    Vectorizer.AI's curve-policy / line-fit model, expressed as a single
    policy plus a distance tolerance rather than three independent booleans.
    """
    if settings.shape_density:
        factor = max(0.05, settings.shape_density / 8.0)
        cfg = replace(
            cfg,
            min_area=max(2, round(cfg.min_area / factor)),
            simplify_eps=max(0.25, min(3.0, cfg.simplify_eps / math.sqrt(factor))),
            colors=max(2, min(256, round(cfg.colors * math.sqrt(factor)))),
        )

    if settings.color_variety:
        factor = max(0.05, settings.color_variety / 4.0)
        cfg = replace(cfg, colors=max(2, min(256, round(cfg.colors * factor))))

    if settings.curve_policy in {"polygon", "smooth"}:
        cfg = replace(cfg, curve_policy=settings.curve_policy)

    if settings.line_fit_tolerance is not None:
        # 0.1 px is the neutral preset. A tighter tolerance demands a closer
        # fit (fewer straight-line substitutions); a looser one permits more
        # lines and therefore fewer nodes.
        cfg = replace(
            cfg,
            line_fit_tol_deg=max(0.5, min(25.0, 3.5 * (settings.line_fit_tolerance / 0.1))),
        )

    if not settings.seam_fill:
        cfg = replace(cfg, seam_stroke_px=0.0)

    return cfg


def _bilateral_smooth(arr: np.ndarray, passes: int, sigma_color: float) -> np.ndarray:
    """Fast vectorized 3x3 edge-preserving bilateral filter."""
    if passes <= 0:
        return arr
    out = arr.astype(np.float32, copy=True)
    inv_two_sigma2 = 1.0 / (2.0 * max(1.0, sigma_color) ** 2 * 3.0)
    offsets = (
        (-1, -1, 0.5), (-1, 0, 0.8), (-1, 1, 0.5),
        (0, -1, 0.8),  (0, 0, 1.0),  (0, 1, 0.8),
        (1, -1, 0.5),  (1, 0, 0.8),  (1, 1, 0.5),
    )
    for _ in range(passes):
        padded = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
        h, w, _ = out.shape
        acc = np.zeros_like(out)
        wsum = np.zeros((h, w, 1), dtype=np.float32)
        for dy, dx, spatial_w in offsets:
            neigh = padded[1 + dy : 1 + dy + h, 1 + dx : 1 + dx + w]
            diff = neigh - out
            dist2 = (diff * diff).sum(axis=2, keepdims=True)
            weight = spatial_w * np.exp(-dist2 * inv_two_sigma2)
            acc += neigh * weight
            wsum += weight
        out = acc / np.maximum(wsum, 1e-6)
    return out


def _rgb_to_opponent(rgb: np.ndarray) -> np.ndarray:
    """Convert RGB [0..255] to a chroma-emphasized perceptual opponent space (Y, R-G, Y-B)."""
    r = rgb[..., 0]
    g = rgb[..., 1]
    b = rgb[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    rg = (r - g) * 1.45
    yb = (0.5 * (r + g) - b) * 1.45
    return np.stack((y, rg, yb), axis=-1)


def _quantize_labels(smoothed: np.ndarray, num_colors: int) -> tuple[np.ndarray, np.ndarray]:
    """Quantize smoothed RGB array to <= num_colors with chroma-preserving K-means refinement."""
    rgb_u8 = np.clip(np.round(smoothed), 0, 255).astype(np.uint8)
    pil_img = Image.fromarray(rgb_u8, mode="RGB")
    quantized = pil_img.quantize(colors=num_colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    raw_pal = quantized.getpalette() or []
    init_labels = np.asarray(quantized, dtype=np.int32)
    unique_ids = np.unique(init_labels)
    centroids_rgb = np.array(
        [raw_pal[idx * 3 : idx * 3 + 3] for idx in unique_ids],
        dtype=np.float32,
    )
    if len(centroids_rgb) == 0:
        return np.zeros(smoothed.shape[:2], dtype=np.int32), np.array([[0, 0, 0]], dtype=np.uint8)

    flat_rgb = smoothed.reshape(-1, 3)
    flat_opp = _rgb_to_opponent(flat_rgb)
    centroids_opp = _rgb_to_opponent(centroids_rgb)
    labels_flat = np.zeros(flat_rgb.shape[0], dtype=np.int32)

    step = max(1, flat_opp.shape[0] // 40_000)
    sample = flat_opp[::step]
    for _ in range(4):
        dists = ((sample[:, None, :] - centroids_opp[None, :, :]) ** 2).sum(axis=2)
        s_labels = np.argmin(dists, axis=1)
        new_centroids = []
        for k in range(len(centroids_opp)):
            pts = sample[s_labels == k]
            if len(pts) > 0:
                new_centroids.append(pts.mean(axis=0))
        if not new_centroids:
            break
        centroids_opp = np.vstack(new_centroids)

    chunk_size = 65_536
    for start in range(0, flat_opp.shape[0], chunk_size):
        chunk = flat_opp[start : start + chunk_size]
        dists = ((chunk[:, None, :] - centroids_opp[None, :, :]) ** 2).sum(axis=2)
        labels_flat[start : start + chunk_size] = np.argmin(dists, axis=1)

    labels = labels_flat.reshape(smoothed.shape[:2])
    used = np.unique(labels)
    remap = np.zeros(len(centroids_opp), dtype=np.int32)
    final_palette: list[list[int]] = []
    for new_id, old_id in enumerate(used):
        remap[old_id] = new_id
        mean_rgb = np.clip(np.round(flat_rgb[labels_flat == old_id].mean(axis=0)), 0, 255).astype(np.uint8)
        final_palette.append([int(mean_rgb[0]), int(mean_rgb[1]), int(mean_rgb[2])])
    labels = remap[labels]
    return labels, np.array(final_palette, dtype=np.uint8)


def _connected_components(labels: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int, tuple[int, int, int, int]]]]:
    """Fast scanline run-length 4-connected component labeling.

    Returns (comp_grid, components) where components[cid] = (label_val, area, (r0, c0, r1, c1)).
    """
    h, w = labels.shape
    comp_grid = np.empty((h, w), dtype=np.int32)
    parent: list[int] = []
    run_labels: list[int] = []
    run_areas: list[int] = []
    run_boxes: list[list[int]] = []  # [r0, c0, r1, c1]

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> int:
        ra, rb = find(a), find(b)
        if ra == rb:
            return ra
        if run_areas[ra] < run_areas[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        run_areas[ra] += run_areas[rb]
        ba, bb = run_boxes[ra], run_boxes[rb]
        if bb[0] < ba[0]:
            ba[0] = bb[0]
        if bb[1] < ba[1]:
            ba[1] = bb[1]
        if bb[2] > ba[2]:
            ba[2] = bb[2]
        if bb[3] > ba[3]:
            ba[3] = bb[3]
        return ra

    prev_runs: list[tuple[int, int, int, int]] = []  # (c0, c1_excl, label, root_id)
    row_run_ids: list[list[tuple[int, int, int]]] = []

    for r in range(h):
        row = labels[r]
        breaks = np.flatnonzero(row[1:] != row[:-1]) + 1
        starts = np.concatenate(([0], breaks))
        ends = np.concatenate((breaks, [w]))
        curr_runs: list[tuple[int, int, int, int]] = []
        r_entries: list[tuple[int, int, int]] = []
        p_idx = 0
        p_len = len(prev_runs)

        for c0_np, c1_np in zip(starts, ends):
            c0 = int(c0_np)
            c1 = int(c1_np)
            lbl = int(row[c0])
            cid = len(parent)
            parent.append(cid)
            run_labels.append(lbl)
            run_areas.append(c1 - c0)
            run_boxes.append([r, c0, r, c1 - 1])

            while p_idx < p_len and prev_runs[p_idx][1] <= c0:
                p_idx += 1
            scan = p_idx
            while scan < p_len and prev_runs[scan][0] < c1:
                if prev_runs[scan][2] == lbl:
                    cid = union(cid, prev_runs[scan][3])
                scan += 1
            curr_runs.append((c0, c1, lbl, cid))
            r_entries.append((c0, c1, cid))

        prev_runs = curr_runs
        row_run_ids.append(r_entries)

    # Flatten union-find roots to dense 0..N-1 component IDs.
    root_map: dict[int, int] = {}
    components: list[tuple[int, int, tuple[int, int, int, int]]] = []
    for raw_id in range(len(parent)):
        root = find(raw_id)
        if root not in root_map:
            root_map[root] = len(components)
            b = run_boxes[root]
            components.append((run_labels[root], run_areas[root], (b[0], b[1], b[2], b[3])))

    for r, entries in enumerate(row_run_ids):
        row_out = comp_grid[r]
        for c0, c1, raw_cid in entries:
            row_out[c0:c1] = root_map[find(raw_cid)]

    return comp_grid, components


def _absorb_speckles(labels: np.ndarray, min_area: int) -> np.ndarray:
    """Merge connected components smaller than min_area into their most frequent neighbor label."""
    if min_area <= 1:
        return labels
    cleaned = labels.copy()
    h, w = cleaned.shape
    comp_grid, components = _connected_components(cleaned)
    small_ids = {cid for cid, (_, area, _) in enumerate(components) if area < min_area}
    if not small_ids:
        return cleaned

    for cid, (lbl, area, (r0, c0, r1, c1)) in enumerate(components):
        if cid not in small_ids:
            continue
        pr0, pc0 = max(0, r0 - 1), max(0, c0 - 1)
        pr1, pc1 = min(h - 1, r1 + 1), min(w - 1, c1 + 1)
        sub_c = comp_grid[pr0 : pr1 + 1, pc0 : pc1 + 1]
        sub_l = cleaned[pr0 : pr1 + 1, pc0 : pc1 + 1]
        mask = sub_c == cid
        # Find 4-connected external neighbors of this component.
        neigh = np.zeros_like(mask)
        neigh[1:, :] |= mask[:-1, :]
        neigh[:-1, :] |= mask[1:, :]
        neigh[:, 1:] |= mask[:, :-1]
        neigh[:, :-1] |= mask[:, 1:]
        neigh &= ~mask
        ext_labels = sub_l[neigh]
        if ext_labels.size == 0:
            continue
        vals, counts = np.unique(ext_labels, return_counts=True)
        replacement = int(vals[int(np.argmax(counts))])
        sub_l[mask] = replacement
    return cleaned


def _trace_component_loops(mask: np.ndarray, offset_r: int, offset_c: int) -> list[list[tuple[float, float]]]:
    """Trace exact closed half-edge loops around a padded local binary mask."""
    bh, bw = mask.shape
    # Pad with 1 False pixel on every side so every boundary edge is internal.
    p = np.pad(mask, 1, mode="constant", constant_values=False)
    # Grid half-edges with foreground on the right (CW outer, CCW holes in screen coords):
    # Top:    p[r, c] and not p[r-1, c] => (c-1, r-1) -> (c, r-1)
    # Right:  p[r, c] and not p[r, c+1] => (c, r-1) -> (c, r)
    # Bottom: p[r, c] and not p[r+1, c] => (c, r) -> (c-1, r)
    # Left:   p[r, c] and not p[r, c-1] => (c-1, r) -> (c-1, r-1)
    edges: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def add_edge(u: tuple[int, int], v: tuple[int, int]) -> None:
        lst = edges.get(u)
        if lst is None:
            edges[u] = [v]
        else:
            lst.append(v)

    top_r, top_c = np.nonzero(p[1:-1, 1:-1] & ~p[:-2, 1:-1])
    for r, c in zip(top_r.tolist(), top_c.tolist()):
        add_edge((c, r), (c + 1, r))

    right_r, right_c = np.nonzero(p[1:-1, 1:-1] & ~p[1:-1, 2:])
    for r, c in zip(right_r.tolist(), right_c.tolist()):
        add_edge((c + 1, r), (c + 1, r + 1))

    bot_r, bot_c = np.nonzero(p[1:-1, 1:-1] & ~p[2:, 1:-1])
    for r, c in zip(bot_r.tolist(), bot_c.tolist()):
        add_edge((c + 1, r + 1), (c, r + 1))

    left_r, left_c = np.nonzero(p[1:-1, 1:-1] & ~p[1:-1, :-2])
    for r, c in zip(left_r.tolist(), left_c.tolist()):
        add_edge((c, r + 1), (c, r))

    loops: list[list[tuple[float, float]]] = []
    # Direction order clockwise in screen coords (y-down): E(0), S(1), W(2), N(3).
    dir_idx = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}

    while edges:
        start = next(iter(edges))
        nxt_list = edges[start]
        nxt = nxt_list.pop()
        if not nxt_list:
            del edges[start]

        pts: list[tuple[int, int]] = [start]
        prev = start
        curr = nxt
        while curr != start:
            pts.append(curr)
            candidates = edges.get(curr)
            if not candidates:
                break
            if len(candidates) == 1:
                nxt = candidates.pop()
                del edges[curr]
            else:
                # Resolve 4-degree saddle by turning right (keeping foreground connected).
                in_dir = (curr[0] - prev[0], curr[1] - prev[1])
                preferred = (dir_idx.get(in_dir, 0) + 1) % 4
                best_i = 0
                best_score = 99
                for i, cand in enumerate(candidates):
                    out_dir = (cand[0] - curr[0], cand[1] - curr[1])
                    d = dir_idx.get(out_dir, 0)
                    score = (d - preferred) % 4
                    if score < best_score:
                        best_score = score
                        best_i = i
                nxt = candidates.pop(best_i)
                if not candidates:
                    del edges[curr]
            prev = curr
            curr = nxt

        if len(pts) >= 4:
            # Drop strictly collinear intermediate integer grid vertices.
            simplified: list[tuple[float, float]] = []
            n = len(pts)
            for i in range(n):
                p0 = pts[(i - 1) % n]
                p1 = pts[i]
                p2 = pts[(i + 1) % n]
                if (p1[0] - p0[0]) * (p2[1] - p1[1]) != (p1[1] - p0[1]) * (p2[0] - p1[0]):
                    simplified.append((float(p1[0] + offset_c), float(p1[1] + offset_r)))
            if len(simplified) >= 3:
                loops.append(simplified)
    return loops


def _douglas_peucker_open(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    stack = [(0, len(pts) - 1)]
    keep = [False] * len(pts)
    keep[0] = True
    keep[-1] = True
    eps2 = eps * eps
    while stack:
        a, b = stack.pop()
        if b - a <= 1:
            continue
        ax, ay = pts[a]
        bx, by = pts[b]
        dx = bx - ax
        dy = by - ay
        len2 = dx * dx + dy * dy
        max_d2 = -1.0
        max_i = -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if len2 <= 1e-12:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                cross = abs((px - ax) * dy - (py - ay) * dx)
                d2 = (cross * cross) / len2
            if d2 > max_d2:
                max_d2 = d2
                max_i = i
        if max_d2 > eps2 and max_i != -1:
            keep[max_i] = True
            stack.append((a, max_i))
            stack.append((max_i, b))
    return [pt for pt, k in zip(pts, keep) if k]


def _simplify_closed_loop(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    n = len(pts)
    if n <= 4:
        return pts
    # Split at two roughly opposite extreme vertices so simplification is seam-invariant.
    x0, y0 = pts[0]
    far_idx = max(range(1, n), key=lambda i: (pts[i][0] - x0) ** 2 + (pts[i][1] - y0) ** 2)
    fx, fy = pts[far_idx]
    opp_idx = max(range(n), key=lambda i: (pts[i][0] - fx) ** 2 + (pts[i][1] - fy) ** 2)
    if opp_idx == far_idx:
        return pts
    a, b = (opp_idx, far_idx) if opp_idx < far_idx else (far_idx, opp_idx)
    arc1 = _douglas_peucker_open(pts[a : b + 1], eps)
    arc2 = _douglas_peucker_open(pts[b:] + pts[: a + 1], eps)
    merged = arc1[:-1] + arc2[:-1]
    return merged if len(merged) >= 3 else pts


def _angle_deg(ux: float, uy: float, vx: float, vy: float) -> float:
    lu = math.hypot(ux, uy)
    lv = math.hypot(vx, vy)
    if lu < 1e-9 or lv < 1e-9:
        return 0.0
    cos_a = max(-1.0, min(1.0, (ux * vx + uy * vy) / (lu * lv)))
    return math.degrees(math.acos(cos_a))


def _relax_smooth_vertices(pts: list[tuple[float, float]], corner_angle_deg: float) -> list[tuple[float, float]]:
    """Apply gentle subpixel relaxation to non-corner vertices to remove grid kinks."""
    n = len(pts)
    if n < 5:
        return pts
    out: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        ux, uy = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
        vx, vy = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
        turn = _angle_deg(ux, uy, vx, vy)
        lu = math.hypot(ux, uy)
        lv = math.hypot(vx, vy)
        is_corner = turn >= corner_angle_deg or (max(lu, lv) > 12.0 and turn >= 20.0)
        if is_corner:
            out.append(p_curr)
        else:
            mx = 0.5 * (p_prev[0] + p_next[0])
            my = 0.5 * (p_prev[1] + p_next[1])
            out.append((0.72 * p_curr[0] + 0.28 * mx, 0.72 * p_curr[1] + 0.28 * my))
    return out


def _fmt(val: float, precision: int) -> str:
    rounded = round(val, precision)
    if abs(rounded) < 10 ** (-precision - 1):
        rounded = 0.0
    if precision == 0 or rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.{precision}f}".rstrip("0").rstrip(".")


def _un_staircase_loop(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Replace short grid staircase corners with midpoint samples while keeping true long corners."""
    n = len(pts)
    if n < 5:
        return pts
    curr = list(pts)
    for _ in range(2):
        out: list[tuple[float, float]] = []
        m = len(curr)
        for i in range(m):
            p_prev = curr[(i - 1) % m]
            p_curr = curr[i]
            p_next = curr[(i + 1) % m]
            lu = math.hypot(p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])
            lv = math.hypot(p_next[0] - p_curr[0], p_next[1] - p_curr[1])
            # Preserve genuine corners where both adjacent straight runs are >= 3.5px.
            if lu >= 3.5 and lv >= 3.5:
                out.append(p_curr)
            else:
                mx = 0.5 * (p_prev[0] + p_next[0])
                my = 0.5 * (p_prev[1] + p_next[1])
                out.append((0.5 * p_curr[0] + 0.5 * mx, 0.5 * p_curr[1] + 0.5 * my))
        curr = out
    return curr


def _loop_to_svg_subpath(
    pts: list[tuple[float, float]],
    scale_x: float,
    scale_y: float,
    cfg: TraceConfig,
) -> str:
    """Convert a closed loop into a smooth corner-preserving cubic Bezier subpath."""
    unstaircased = _un_staircase_loop(pts)
    simplified = _simplify_closed_loop(unstaircased, cfg.simplify_eps)
    relaxed = _relax_smooth_vertices(simplified, cfg.corner_angle_deg)
    n = len(relaxed)
    if n < 3:
        return ""

    scaled = [(x * scale_x, y * scale_y) for x, y in relaxed]
    corners = [False] * n
    tangents: list[tuple[float, float]] = [(0.0, 0.0)] * n

    for i in range(n):
        p0 = scaled[(i - 1) % n]
        p1 = scaled[i]
        p2 = scaled[(i + 1) % n]
        ux, uy = p1[0] - p0[0], p1[1] - p0[1]
        vx, vy = p2[0] - p1[0], p2[1] - p1[1]
        lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
        turn = _angle_deg(ux, uy, vx, vy)
        if turn >= cfg.corner_angle_deg or (max(lu, lv) > 14.0 * max(scale_x, scale_y) and turn >= 20.0):
            corners[i] = True
        else:
            tx, ty = p2[0] - p0[0], p2[1] - p0[1]
            lt = math.hypot(tx, ty)
            tangents[i] = (tx / lt, ty / lt) if lt > 1e-9 else (0.0, 0.0)

    prec = cfg.precision
    policy = cfg.curve_policy
    parts = [f"M{_fmt(scaled[0][0], prec)},{_fmt(scaled[0][1], prec)}"]
    for i in range(n):
        j = (i + 1) % n
        p1 = scaled[i]
        p2 = scaled[j]
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        chord = math.hypot(dx, dy)
        if chord < 1e-6:
            continue

        if policy == "polygon":
            # Explicit polygon output: every segment is a straight line.
            parts.append(f"L{_fmt(p2[0], prec)},{_fmt(p2[1], prec)}")
            continue

        c_start = corners[i]
        c_end = corners[j]
        if c_start and c_end:
            parts.append(f"L{_fmt(p2[0], prec)},{_fmt(p2[1], prec)}")
            continue

        ux, uy = dx / chord, dy / chord
        t1 = (ux, uy) if c_start else tangents[i]
        t2 = (ux, uy) if c_end else tangents[j]
        # Clamp tangents that diverge steeply from the chord so handles never spike or loop.
        dot1 = t1[0] * ux + t1[1] * uy
        dot2 = t2[0] * ux + t2[1] * uy
        if dot1 <= 0.35:
            t1 = (ux, uy)
            dot1 = 1.0
        if dot2 <= 0.35:
            t2 = (ux, uy)
            dot2 = 1.0

        dev1 = _angle_deg(t1[0], t1[1], ux, uy)
        dev2 = _angle_deg(t2[0], t2[1], ux, uy)
        # "smooth" never flattens a gentle run to a line; "auto" substitutes a
        # line whenever both tangents sit inside the fitted line tolerance.
        if policy != "smooth" and dev1 < cfg.line_fit_tol_deg and dev2 < cfg.line_fit_tol_deg:
            parts.append(f"L{_fmt(p2[0], prec)},{_fmt(p2[1], prec)}")
            continue

        arm1 = chord * 0.28 * min(1.0, dot1)
        arm2 = chord * 0.28 * min(1.0, dot2)
        c1x, c1y = p1[0] + t1[0] * arm1, p1[1] + t1[1] * arm1
        c2x, c2y = p2[0] - t2[0] * arm2, p2[1] - t2[1] * arm2
        parts.append(
            f"C{_fmt(c1x, prec)},{_fmt(c1y, prec)} "
            f"{_fmt(c2x, prec)},{_fmt(c2y, prec)} "
            f"{_fmt(p2[0], prec)},{_fmt(p2[1], prec)}"
        )
    parts.append("Z")
    return "".join(parts)


def _fit_gradient(
    mask: np.ndarray,
    rgb: np.ndarray,
    cid: int,
    scale_x: float,
    scale_y: float,
) -> tuple[str, str] | None:
    """Fit a linear RGB gradient to a component when a plane explains it.

    Returns ``(definition, fill_url)`` or ``None``. The residual gate keeps
    textured or multi-tone regions on the flat-fill path.
    """
    ys, xs = np.nonzero(mask)
    if len(xs) < 120:
        return None
    height, width = mask.shape
    x_norm = xs / max(1, width - 1)
    y_norm = ys / max(1, height - 1)
    design = np.stack([x_norm, y_norm, np.ones_like(x_norm)], axis=1)
    samples = rgb[ys, xs].astype(np.float64)
    try:
        coefficients, _, _, _ = np.linalg.lstsq(design, samples, rcond=None)
    except np.linalg.LinAlgError:
        return None
    predicted = design @ coefficients
    residual = float(np.sqrt(np.mean((predicted - samples) ** 2)))
    if residual > 14.0:
        return None
    # One shared direction for the gradient; the per-channel coefficients
    # still determine the endpoint colours.
    gx = float(np.mean(coefficients[0]))
    gy = float(np.mean(coefficients[1]))
    magnitude = math.hypot(gx, gy)
    if magnitude < 4.0:
        return None
    projection = x_norm * gx + y_norm * gy
    first, last = int(np.argmin(projection)), int(np.argmax(projection))
    if abs(projection[first] - projection[last]) < 1e-6:
        return None
    start = np.clip(predicted[first], 0, 255).astype(int)
    end = np.clip(predicted[last], 0, 255).astype(int)
    mid = ((start + end) / 2).astype(int)
    x1, y1 = xs[first] * scale_x, ys[first] * scale_y
    x2, y2 = xs[last] * scale_x, ys[last] * scale_y
    gradient_id = f"grad-{cid}"
    definition = (
        f'<linearGradient id="{gradient_id}" gradientUnits="userSpaceOnUse" '
        f'x1="{_fmt(x1, 2)}" y1="{_fmt(y1, 2)}" x2="{_fmt(x2, 2)}" y2="{_fmt(y2, 2)}">'
        f'<stop offset="0" stop-color="#{start[0]:02x}{start[1]:02x}{start[2]:02x}"/>'
        f'<stop offset="0.5" stop-color="#{mid[0]:02x}{mid[1]:02x}{mid[2]:02x}"/>'
        f'<stop offset="1" stop-color="#{end[0]:02x}{end[1]:02x}{end[2]:02x}"/>'
        "</linearGradient>"
    )
    return definition, f"url(#{gradient_id})"


def _primitive_element(
    loop: list[tuple[float, float]],
    scale_x: float,
    scale_y: float,
    color: str,
    stroke_attr: str,
) -> str | None:
    """Fit a true circle/ellipse/rect when the contour is close enough.

    The fit is deliberately conservative: a false primitive is worse than a
    path because it changes editability and can hide a real silhouette defect.
    """
    if len(loop) < 8:
        return None
    xs = [point[0] for point in loop]
    ys = [point[1] for point in loop]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    width, height = max_x - min_x, max_y - min_y
    if width <= 2 or height <= 2:
        return None
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    rx, ry = width / 2.0, height / 2.0

    # Circle: isotropic bbox and near-constant radius.
    if abs(width - height) / max(width, height) <= 0.08:
        radii = [math.hypot(x - cx, y - cy) for x, y in loop]
        mean_radius = sum(radii) / len(radii)
        if mean_radius > 2 and max(abs(radius - mean_radius) for radius in radii) / mean_radius <= 0.07:
            return (
                f'<circle cx="{_fmt(cx * scale_x, 2)}" cy="{_fmt(cy * scale_y, 2)}" '
                f'r="{_fmt(mean_radius * (scale_x + scale_y) / 2, 2)}" fill="{color}"{stroke_attr}/>'
            )

    # Axis-aligned rectangle: almost every point sits on one of four edges and
    # the contour fills its bounding box.
    edge_tolerance = max(1.5, 0.04 * max(width, height))
    on_edge = sum(
        1
        for x, y in loop
        if min(abs(x - min_x), abs(x - max_x), abs(y - min_y), abs(y - max_y)) <= edge_tolerance
    )
    bbox_area = width * height
    polygon_area = 0.0
    for index, (x1, y1) in enumerate(loop):
        x2, y2 = loop[(index + 1) % len(loop)]
        polygon_area += x1 * y2 - x2 * y1
    polygon_area = abs(polygon_area) / 2.0
    if on_edge / len(loop) >= 0.94 and polygon_area / bbox_area >= 0.9:
        return (
            f'<rect x="{_fmt(min_x * scale_x, 2)}" y="{_fmt(min_y * scale_y, 2)}" '
            f'width="{_fmt(width * scale_x, 2)}" height="{_fmt(height * scale_y, 2)}" '
            f'fill="{color}"{stroke_attr}/>'
        )

    # Ellipse: bbox-aligned and close to the implicit ellipse.
    if rx > 2 and ry > 2:
        deviations = []
        for x, y in loop:
            normalized = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            deviations.append(abs(normalized - 1.0))
        if sum(deviations) / len(deviations) <= 0.06:
            return (
                f'<ellipse cx="{_fmt(cx * scale_x, 2)}" cy="{_fmt(cy * scale_y, 2)}" '
                f'rx="{_fmt(rx * scale_x, 2)}" ry="{_fmt(ry * scale_y, 2)}" '
                f'fill="{color}"{stroke_attr}/>'
            )
    return None


def _detect_transparent_bg_mask(image: Image.Image) -> np.ndarray | None:
    """Return a boolean foreground mask when background_treatment='transparent'."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        alpha = np.asarray(rgba.getchannel("A"))
        return alpha >= 128
    return None


def trace_image_to_svg(image_path: str | Path, settings: GenerationSettings) -> str:
    """Trace a raster image file into a clean, smooth, layered SVG document."""
    with Image.open(image_path) as raw:
        oriented = ImageOps.exif_transpose(raw)
        oriented.load()
        orig_w, orig_h = oriented.size
        cfg = _resolve_config(oriented, settings)

        fg_mask_orig = (
            _detect_transparent_bg_mask(oriented)
            if settings.background_treatment == "transparent"
            else None
        )
        if oriented.mode in ("RGBA", "LA", "PA") or "transparency" in oriented.info:
            rgba = oriented.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            rgb_img = bg
        else:
            rgb_img = oriented.convert("RGB")

        scale_down = min(1.0, cfg.max_edge / max(1, max(orig_w, orig_h)))
        work_w = max(8, round(orig_w * scale_down))
        work_h = max(8, round(orig_h * scale_down))
        work_img = rgb_img.resize((work_w, work_h), Image.Resampling.LANCZOS)
        arr = np.asarray(work_img, dtype=np.float32)

        fg_mask: np.ndarray | None = None
        if fg_mask_orig is not None:
            mask_pil = Image.fromarray((fg_mask_orig.astype(np.uint8) * 255), mode="L").resize(
                (work_w, work_h), Image.Resampling.NEAREST
            )
            fg_mask = np.asarray(mask_pil) >= 128

    smoothed = _bilateral_smooth(arr, cfg.bilateral_passes, cfg.sigma_color)
    labels, palette = _quantize_labels(smoothed, cfg.colors)
    labels = _absorb_speckles(labels, cfg.min_area)

    # Guard against path-command explosion on ultra-dense textures: step up speckle threshold once.
    comp_grid, components = _connected_components(labels)
    if len(components) > 950:
        stepped_area = max(cfg.min_area * 2, int((work_w * work_h) * 0.00025))
        labels = _absorb_speckles(labels, stepped_area)
        comp_grid, components = _connected_components(labels)

    # Identify background label from border pixels unless background_treatment == 'white'.
    border_pixels = np.concatenate(
        [labels[0, :], labels[-1, :], labels[1:-1, 0], labels[1:-1, -1]]
    )
    b_vals, b_counts = np.unique(border_pixels, return_counts=True)
    bg_label = int(b_vals[int(np.argmax(b_counts))])

    transparent_bg = settings.background_treatment == "transparent"
    white_bg = settings.background_treatment == "white"

    scale_x = orig_w / work_w
    scale_y = orig_h / work_h
    seam_w = _fmt(cfg.seam_stroke_px * max(scale_x, scale_y), 2)

    # Order components back-to-front by area (largest base masses first, finer details on top)
    # so every enclosed island paints on top of its enclosing parent.
    ordered = sorted(enumerate(components), key=lambda item: (-item[1][1], item[0]))

    def hex_of(lbl: int) -> str:
        r, g, b = palette[lbl]
        return f"#{int(r):02x}{int(g):02x}{int(b):02x}"

    total_px = work_w * work_h
    bands: dict[str, list[str]] = {
        "base-shapes": [],
        "midtones": [],
        "details": [],
        "fine-accents": [],
    }
    gradient_defs: list[str] = []

    for cid, (lbl, area, (r0, c0, r1, c1)) in ordered:
        touches_border = r0 == 0 or c0 == 0 or r1 == work_h - 1 or c1 == work_w - 1
        if lbl == bg_label and touches_border and not white_bg:
            # Border-connected background is emitted cleanly once as the base <rect>
            # (or omitted when background_treatment='transparent').
            continue
        sub_mask = comp_grid[r0 : r1 + 1, c0 : c1 + 1] == cid
        if fg_mask is not None:
            sub_mask = sub_mask & fg_mask[r0 : r1 + 1, c0 : c1 + 1]
            if not sub_mask.any():
                continue
        loops = _trace_component_loops(sub_mask, r0, c0)
        if not loops:
            continue
        subpaths = [
            sp for sp in (_loop_to_svg_subpath(loop, scale_x, scale_y, cfg) for loop in loops) if sp
        ]
        if not subpaths:
            continue
        d = " ".join(subpaths)
        color = hex_of(lbl)
        fill_rule = ' fill-rule="evenodd"' if len(subpaths) > 1 else ""
        area_frac = area / max(1, total_px)
        gradient_fill: str | None = None
        if settings.fit_gradients and len(gradient_defs) < 32 and area_frac >= 0.01:
            fitted = _fit_gradient(comp_grid == cid, smoothed, cid, scale_x, scale_y)
            if fitted is not None:
                definition, gradient_fill = fitted
                gradient_defs.append(definition)
        # Larger under-layers get the full seam stroke so abutting regions never expose
        # background hairline cracks; tiny accents stay crisp.
        local_seam = seam_w if area_frac >= 0.0008 else _fmt(float(seam_w) * 0.55, 2)
        stroke_attr = (
            f' stroke="{color}" stroke-width="{local_seam}" stroke-linejoin="round"'
            if float(local_seam) > 0
            else ""
        )
        primitive = (
            _primitive_element(
                loops[0], scale_x, scale_y, gradient_fill or color, stroke_attr
            )
            if settings.fit_primitives and len(loops) == 1
            else None
        )
        path_el = primitive or (
            f'<path d="{d}" fill="{gradient_fill or color}"{fill_rule}{stroke_attr}/>'
        )
        if area_frac >= 0.03:
            bands["base-shapes"].append(path_el)
        elif area_frac >= 0.005:
            bands["midtones"].append(path_el)
        elif area_frac >= 0.0008:
            bands["details"].append(path_el)
        else:
            bands["fine-accents"].append(path_el)

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {orig_w} {orig_h}" '
        f'width="{orig_w}" height="{orig_h}" role="img" aria-label="Vector reconstruction">'
    ]
    if gradient_defs:
        lines.append("  <defs>")
        lines.extend(f"    {definition}" for definition in gradient_defs)
        lines.append("  </defs>")
    if not transparent_bg:
        bg_fill = "#ffffff" if white_bg else hex_of(bg_label)
        lines.append('  <g id="background">')
        lines.append(f'    <rect x="0" y="0" width="{orig_w}" height="{orig_h}" fill="{bg_fill}"/>')
        lines.append("  </g>")

    for band_name in ("base-shapes", "midtones", "details", "fine-accents"):
        items = bands[band_name]
        if not items:
            continue
        lines.append(f'  <g id="{band_name}">')
        for path_el in items:
            lines.append(f"    {path_el}")
        lines.append("  </g>")

    lines.append("</svg>")
    return "\n".join(lines) + "\n"
