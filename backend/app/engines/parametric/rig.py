"""Typed, versioned rig contract for the Head Geometry Brain.

This module is pure domain: no transport, storage, UI, clock or randomness.
Euler angles are the single authoritative pose representation; the JSON
schema intentionally omits the redundant quaternion from the source report.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _finite_vector(values: list[float]) -> list[float]:
    if len(values) != 3 or not all(math.isfinite(float(value)) for value in values):
        raise ValueError("expected three finite coordinates")
    return [float(value) for value in values]


class Point3(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=-10, le=10)
    y: float = Field(ge=-10, le=10)
    z: float = Field(ge=-10, le=10)

    @field_validator("x", "y", "z")
    @classmethod
    def finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("coordinate must be finite")
        return value


class Viewport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = Field(default=1000, ge=64, le=4096)
    height: int = Field(default=1000, ge=64, le=4096)
    cx: float = Field(default=500, ge=-4096, le=4096)
    cy: float = Field(default=460, ge=-4096, le=4096)
    scalePxPerR: float = Field(default=240.0, ge=1.0, le=2048.0)


class Camera(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projectionMode: Literal["perspective", "orthographic"] = "perspective"
    focalLengthMm: float = Field(default=85.0, ge=12.0, le=300.0)
    distanceOverRadius: float = Field(default=14.0, ge=2.0, le=100.0)
    viewport: Viewport = Field(default_factory=Viewport)


class Euler(BaseModel):
    model_config = ConfigDict(extra="forbid")

    yaw: float = Field(default=-28.0, ge=-180.0, le=180.0)
    pitch: float = Field(default=-6.0, ge=-180.0, le=180.0)
    roll: float = Field(default=3.5, ge=-180.0, le=180.0)


class Pose(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eulerDeg: Euler = Field(default_factory=Euler)
    lightDirection: list[float] = Field(default_factory=lambda: [0.58, 0.65, 0.49])

    @field_validator("lightDirection")
    @classmethod
    def light_is_finite(cls, value: list[float]) -> list[float]:
        return _finite_vector(value)


class MuzzleCylinder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    radiusR: float = Field(default=0.36, ge=0.05, le=1.0)
    centerZ: float = Field(default=0.56, ge=-1.0, le=2.0)
    yTop: float = Field(default=-0.6667, ge=-3.0, le=3.0)
    yBottom: float = Field(default=-1.3333, ge=-3.0, le=3.0)


class TMJPivot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(default=0.7454, ge=-3.0, le=3.0)
    y: float = Field(default=-0.35, ge=-3.0, le=3.0)
    z: float = Field(default=0.05, ge=-3.0, le=3.0)


class LoomisScaffold(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sphereRadiusR: float = Field(default=1.0, ge=0.1, le=10.0)
    sideSliceRadiusRatio: float = Field(default=0.666667, ge=0.1, le=0.95)
    sideSliceOffsetX: float = Field(default=0.745356, ge=0.0, le=3.0)
    totalHeadHeightInR: float = Field(default=2.333333, ge=1.0, le=5.0)
    muzzleCylinder: MuzzleCylinder = Field(default_factory=MuzzleCylinder)
    tmjPivot: TMJPivot = Field(default_factory=TMJPivot)
    jawDropDeg: float = Field(default=0.0, ge=-30.0, le=45.0)


class StyleMultipliers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eyeHeight: float = Field(default=1.0, ge=0.4, le=2.0)
    eyeWidth: float = Field(default=1.0, ge=0.4, le=2.0)
    noseWidth: float = Field(default=1.0, ge=0.4, le=2.0)
    noseHeight: float = Field(default=1.0, ge=0.4, le=2.0)
    mouthWidth: float = Field(default=1.0, ge=0.4, le=2.0)
    craniumScale: float = Field(default=1.0, ge=0.4, le=2.0)
    jawBezierTension: float = Field(default=0.55, ge=0.2, le=1.0)
    caricatureExaggerationK: float = Field(default=1.0, ge=0.0, le=3.0)


class Proportions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset: Literal["realistic_canon", "stylized", "caricature"] = "realistic_canon"
    eyeLineNormalizedY: float = Field(default=0.5, ge=0.35, le=0.65)
    eyeWidthModules: float = Field(default=5.0, ge=3.0, le=7.0)
    thirdsWeights: dict[str, float] = Field(
        default_factory=lambda: {"cranialCrown": 0.5, "upper": 1.0, "middle": 1.0, "lower": 1.0}
    )
    styleMultipliers: StyleMultipliers = Field(default_factory=StyleMultipliers)


class Anthropometry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cephalicIndex: float = Field(default=0.79, ge=0.6, le=1.1)
    nasalIndex: float = Field(default=0.70, ge=0.4, le=1.2)
    prognathismOffsetZ: float = Field(default=0.0, ge=-0.5, le=0.5)
    zygomaticBreadthOffset: float = Field(default=0.0, ge=-0.5, le=0.5)
    canthalTiltDeg: float = Field(default=2.5, ge=-15.0, le=15.0)
    epicanthicFoldWeight: float = Field(default=0.0, ge=0.0, le=1.0)


class DemographicMorphs(BaseModel):
    """Explicit stylisation inputs. Never inferred from a user image."""

    model_config = ConfigDict(extra="forbid")

    ageYears: float = Field(default=28.0, ge=0.0, le=100.0)
    sexDimorphism: float = Field(default=0.0, ge=-1.0, le=1.0)
    anthropometry: Anthropometry = Field(default_factory=Anthropometry)


class ExpressionFACS(BaseModel):
    model_config = ConfigDict(extra="forbid")

    AU1_innerBrowRaiser: float = Field(default=0.0, ge=0.0, le=1.0)
    AU2_outerBrowRaiser: float = Field(default=0.0, ge=0.0, le=1.0)
    AU4_browLowerer: float = Field(default=0.0, ge=0.0, le=1.0)
    AU6_cheekRaiser: float = Field(default=0.0, ge=0.0, le=1.0)
    AU9_noseWrinkler: float = Field(default=0.0, ge=0.0, le=1.0)
    AU12_lipCornerPuller: float = Field(default=0.0, ge=0.0, le=1.0)
    AU15_lipCornerDepressor: float = Field(default=0.0, ge=0.0, le=1.0)
    AU26_jawDrop: float = Field(default=0.0, ge=0.0, le=1.0)


class GoldenRatioOverlay(BaseModel):
    """Aesthetic calipers only. Accepted for compatibility; never moves geometry."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    mode: Literal["aesthetic_caliper_only"] = "aesthetic_caliper_only"
    showDecagonMask: bool = False


class Landmark3D(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    zone: Literal["rigid", "elastic", "jaw_hinge"] = "rigid"
    pos: list[float] = Field(min_length=3, max_length=3)

    @field_validator("pos")
    @classmethod
    def finite_pos(cls, value: list[float]) -> list[float]:
        return _finite_vector(value)


class SplineChain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")
    interpolation: Literal["centripetal_catmull_rom"] = "centripetal_catmull_rom"
    tension: float = Field(default=0.5, ge=0.2, le=1.0)
    landmarkChain: list[str] = Field(min_length=2, max_length=16)
    symmetricMirror: bool = False


class HeadRig(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schemaVersion: str = "1.0.0"
    rigId: str = Field(
        default="canonical_adult_hybrid_v1",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    units: str = "normalized_sphere_radius_R"
    camera: Camera = Field(default_factory=Camera)
    pose: Pose = Field(default_factory=Pose)
    loomisScaffold: LoomisScaffold = Field(default_factory=LoomisScaffold)
    proportions: Proportions = Field(default_factory=Proportions)
    demographicMorphs: DemographicMorphs = Field(default_factory=DemographicMorphs)
    expressionFACS: ExpressionFACS = Field(default_factory=ExpressionFACS)
    landmarks3D: list[Landmark3D] = Field(default_factory=lambda: [])
    reillySplines: list[SplineChain] = Field(default_factory=lambda: [])
    snappingConstraints: dict[str, Any] = Field(default_factory=dict)
    goldenRatioOverlay: GoldenRatioOverlay = Field(default_factory=GoldenRatioOverlay)

    @model_validator(mode="after")
    def registry_is_consistent(self) -> "HeadRig":
        ids = [item.id for item in self.landmarks3D]
        if len(ids) != len(set(ids)):
            raise ValueError("landmark ids must be unique")
        if len(self.landmarks3D) > 128:
            raise ValueError("at most 128 landmarks are supported")
        for chain in self.reillySplines:
            for name in chain.landmarkChain:
                if name not in ids:
                    raise ValueError(f"unknown landmark {name!r} in spline {chain.id!r}")
        if len(self.reillySplines) > 16:
            raise ValueError("at most 16 splines are supported")
        return self


__all__ = [
    "Anthropometry", "Camera", "DemographicMorphs", "Euler", "ExpressionFACS",
    "GoldenRatioOverlay", "HeadRig", "Landmark3D", "LoomisScaffold", "Point3",
    "Pose", "Proportions", "SplineChain", "StyleMultipliers", "Viewport",
]
