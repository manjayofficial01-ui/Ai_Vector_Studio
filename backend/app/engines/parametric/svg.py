"""Deterministic SVG emission for the Head Geometry Brain.

The emitter writes a fixed element order, fixed numeric precision and a fixed
colour vocabulary. No clock, random source or host API is consulted, so the
same rig always produces the same bytes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from app.engines.parametric.geometry import apply_morphs, project
from app.engines.parametric.rig import HeadRig
from app.engines.parametric.splines import catmull_rom_path, fmt

_OUTER_CONTOUR = [
    "TEMPLE_L", "EAR_T_L", "GON_L", "MEN", "GON_R", "EAR_T_R", "TEMPLE_R", "TRI", "VTX",
]


@dataclass(frozen=True)
class HeadRender:
    svg: str
    digest: str
    geometry: dict[str, Any]


def rig_digest(rig: HeadRig) -> str:
    canonical = json.dumps(rig.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def render_head(rig: HeadRig) -> HeadRender:
    """Render a certified-ready SVG from a validated rig. Pure and deterministic."""
    points = apply_morphs(rig)
    projected = project(points, rig)
    missing = [name for name in _OUTER_CONTOUR if name not in projected]
    if missing:
        from app.engines.parametric.geometry import GeometryError

        raise GeometryError("outer contour references missing landmarks: " + ", ".join(missing))

    viewport = rig.camera.viewport
    text_label = escape(rig.rigId)
    aria_label = quoteattr(f"Parametric head {rig.rigId}")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {viewport.width} {viewport.height}" '
        f'width="{viewport.width}" height="{viewport.height}" '
        f'id="node-svg-1" role="img" aria-label={aria_label}>',
        '<title id="node-title-1">Parametric human head</title>',
        f'<desc id="node-desc-1">Deterministic construction from rig {text_label}. '
        "Stylised geometry, not an identity inference.</desc>",
    ]

    contour = catmull_rom_path(
        [projected[name] for name in _OUTER_CONTOUR],
        tension=rig.proportions.styleMultipliers.jawBezierTension,
        closed=True,
    )
    parts.extend(
        [
            '<g id="head-silhouette" fill="#e8eef7" stroke="#1f2937" stroke-width="2">',
            f'<path id="outer-contour" d="{contour}" />',
            "</g>",
            '<g id="reilly-rhythms" fill="none" stroke="#1d4ed8" stroke-width="1.5" opacity="0.85">',
        ]
    )
    for chain in rig.reillySplines:
        path = catmull_rom_path(
            [projected[name] for name in chain.landmarkChain], tension=chain.tension
        )
        parts.append(f'<path id={quoteattr(chain.id)} d="{path}" />')
    parts.append("</g>")

    parts.append('<g id="landmarks" fill="#b45309">')
    for name in sorted(projected):
        u, v = projected[name]
        circle_id = quoteattr("lm-" + name)
        parts.append(f'<circle id={circle_id} cx="{fmt(u)}" cy="{fmt(v)}" r="2.5" />')
    parts.append("</g></svg>")

    svg = "".join(parts)
    geometry = {
        "landmarkCount": len(projected),
        "splineCount": len(rig.reillySplines),
        "digest": rig_digest(rig),
        "viewBox": f"0 0 {viewport.width} {viewport.height}",
    }
    return HeadRender(svg=svg, digest=geometry["digest"], geometry=geometry)


__all__ = ["HeadRender", "render_head", "rig_digest"]
