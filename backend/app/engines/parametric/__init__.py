"""Head Geometry Brain: pure, deterministic parametric head construction."""

from app.engines.parametric.geometry import (
    GeometryError,
    apply_morphs,
    canonical_landmarks,
    default_chains,
    default_rig,
    project,
)
from app.engines.parametric.rig import HeadRig
from app.engines.parametric.svg import HeadRender, render_head, rig_digest

__all__ = [
    "GeometryError", "HeadRender", "HeadRig", "apply_morphs", "canonical_landmarks",
    "default_chains", "default_rig", "project", "render_head", "rig_digest",
]
