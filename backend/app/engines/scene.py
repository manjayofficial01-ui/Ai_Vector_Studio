"""Visual scene interpretation engine.

Produces a concise, observable scene description — never private chain-of-thought.
The default implementation is deterministic and derived from image statistics.
A provider-driven structured pass can replace it when the model declares
structured_output support.
"""

from __future__ import annotations

import json
import re
from typing import Any

from PIL import Image, ImageFilter, ImageStat

from app.models.schemas import SceneObject, ScenePlan, TransformMetadata


def heuristic_plan(path: Any, metadata: TransformMetadata | None = None) -> ScenePlan:
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        small = rgb.copy()
        small.thumbnail((96, 96))
        stat = ImageStat.Stat(small)
        edges = small.convert("L").filter(ImageFilter.FIND_EDGES)
        edge_stat = ImageStat.Stat(edges)
        edge_density = min(1.0, (edge_stat.mean[0] or 0) / 96.0)
        quantized = small.quantize(colors=6).convert("RGB")
        palette = quantized.getcolors() or []
        palette.sort(reverse=True)
        colors = [
            "#%02x%02x%02x" % pixels[:3] for count, pixels in palette[:5] if pixels
        ]
        width, height = rgb.size

    ratio = width / max(1, height)
    category = "graphic" if edge_density < 0.25 else "detailed-scene"
    if metadata is not None and metadata.original_width and metadata.feature_width:
        content_ratio = metadata.feature_width / max(1, metadata.feature_height)
        ratio = content_ratio

    objects = [
        SceneObject(name="background", kind="surface", bbox=[0, 0, width, height], color=colors[0] if colors else None),
        SceneObject(name="primary-subject", kind="shape", bbox=[round(width * 0.2), round(height * 0.2), round(width * 0.8), round(height * 0.8)], color=colors[1] if len(colors) > 1 else None),
    ]
    plan = ScenePlan(
        category=category,
        canvas={"width": width, "height": height, "aspectRatio": round(ratio, 4)},
        objects=objects,
        background=colors[0] if colors else None,
        layer_order=["background", "primary-subject", "details"],
        dominant_colors=colors,
        gradients=[],
        text_content=[],
        complexity="high" if edge_density > 0.5 else "moderate",
        uncertainties=["Small text and occluded boundaries require inspection"],
    )
    return plan


async def provider_plan(
    provider: Any,
    request: Any,
    fallback: ScenePlan,
) -> ScenePlan:
    """Optional structured scene pass. Falls back to the deterministic plan."""
    if not provider.capabilities().structured_output:
        return fallback
    try:
        from app.engines.providers.base import GenerationChunk

        chunks: list[str] = []
        async for chunk in provider.stream(request):
            if chunk.delta:
                chunks.append(chunk.delta)
        text = "".join(chunks)
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return fallback
        data: dict[str, Any] = json.loads(match.group())
        return ScenePlan(**{**fallback.model_dump(), **data})
    except Exception:
        return fallback


def plan_to_text(plan: ScenePlan) -> str:
    return json.dumps(plan.model_dump(), ensure_ascii=False)


def build_visual_guide(path: Any, metadata: TransformMetadata | None = None) -> str:
    """Compute a concise spatial palette & layout guide for VLM coordinate grounding."""
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        orig_w, orig_h = rgb.size
        thumb = rgb.copy()
        thumb.thumbnail((160, 160), Image.Resampling.BILINEAR)

        quantized = thumb.quantize(colors=8, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pal = quantized.getpalette() or []
        counts = sorted(quantized.getcolors() or [], reverse=True)
        total = max(1, sum(c for c, _ in counts))
        palette_desc = [
            f"#{pal[idx * 3]:02x}{pal[idx * 3 + 1]:02x}{pal[idx * 3 + 2]:02x} ({round(c * 100 / total)}%)"
            for c, idx in counts[:8]
            if idx * 3 + 2 < len(pal)
        ]

        # 4x4 spatial dominant color grid so the VLM aligns shapes to exact canvas zones.
        tw, th = thumb.size
        grid_rows: list[str] = []
        for gy in range(4):
            y0, y1 = (gy * th) // 4, max(1, ((gy + 1) * th) // 4)
            cells: list[str] = []
            for gx in range(4):
                x0, x1 = (gx * tw) // 4, max(1, ((gx + 1) * tw) // 4)
                cell = thumb.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1)))
                stat = ImageStat.Stat(cell)
                r, g, b = (int(round(v)) for v in stat.mean[:3])
                cells.append(f"#{r:02x}{g:02x}{b:02x}")
            grid_rows.append(" | ".join(cells))

    w = metadata.original_width if metadata and metadata.original_width else orig_w
    h = metadata.original_height if metadata and metadata.original_height else orig_h
    ratio = round(w / max(1, h), 4)
    return (
        f"Canvas: exact viewBox=\"0 0 {w} {h}\" (width={w}, height={h}, aspect_ratio={ratio}).\n"
        f"Dominant colors: {', '.join(palette_desc)}.\n"
        "4x4 spatial mean colors (top-to-bottom, left-to-right):\n"
        + "\n".join(f"  Row {i + 1}: {row}" for i, row in enumerate(grid_rows))
    )
