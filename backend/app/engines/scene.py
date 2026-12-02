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
