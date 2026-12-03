"""Pure geometry for the Head Geometry Brain.

All constants are expressed in the spec's normalized sphere-radius space:
+Y is up, +Z is forward, and the cranial sphere is centred at the origin.
Empirical anthropometric values are deliberately *not* asserted here; the
supplied values are constructive defaults from the source specification.
"""

from __future__ import annotations

import math
from typing import Iterable

from app.engines.parametric.rig import HeadRig, Landmark3D, SplineChain

Vec = tuple[float, float, float]


class GeometryError(ValueError):
    """A rig is syntactically valid but geometrically not renderable."""


# id, zone, (x, y, z) in R units. Left-side entries are mirrored to the right.
_CANONICAL_LEFT: list[tuple[str, str, Vec]] = [
    ("EYE_L", "rigid", (-0.326, -0.1667, 0.83)),
    ("CAN_IN_L", "elastic", (-0.163, -0.178, 0.85)),
    ("CAN_OUT_L", "elastic", (-0.490, -0.162, 0.72)),
    ("ORBIT_INF_L", "elastic", (-0.330, -0.290, 0.80)),
    ("SUPRA_ORBIT_L", "elastic", (-0.290, -0.050, 0.87)),
    ("TEMPLE_L", "rigid", (-0.720, 0.080, 0.52)),
    ("ZYG_L", "rigid", (-0.780, -0.283, 0.56)),
    ("ALA_L", "elastic", (-0.168, -0.633, 0.91)),
    ("CHE_L", "elastic", (-0.292, -0.895, 0.805)),
    ("GON_L", "jaw_hinge", (-0.595, -0.913, 0.117)),
    ("EAR_T_L", "rigid", (-0.780, 0.000, -0.050)),
    ("EAR_B_L", "rigid", (-0.760, -0.6667, 0.020)),
    ("TRG_L", "rigid", (-0.800, -0.350, -0.080)),
]

_CANONICAL_CENTRAL: list[tuple[str, str, Vec]] = [
    ("VTX", "rigid", (0.0, 1.0, -0.11)),
    ("TRI", "rigid", (0.0, 0.6667, 0.7454)),
    ("GLA", "rigid", (0.0, 0.0, 0.96)),
    ("NAS", "rigid", (0.0, -0.085, 0.90)),
    ("PRN", "elastic", (0.0, -0.587, 1.13)),
    ("SUB", "rigid", (0.0, -0.6667, 0.945)),
    ("STO", "elastic", (0.0, -0.8889, 0.933)),
    ("SUL", "jaw_hinge", (0.0, -1.053, 0.863)),
    ("MEN", "jaw_hinge", (0.0, -1.3333, 0.816)),
    ("OCC", "rigid", (0.0, 0.400, -0.415)),
]

_DEFAULT_CHAINS: list[tuple[str, float, list[str]]] = [
    ("reilly_keystone_L", 0.50, ["SUPRA_ORBIT_L", "GLA", "NAS", "ALA_L"]),
    ("reilly_zygomatic_L", 0.50, ["EAR_T_L", "ZYG_L", "CHE_L", "MEN"]),
    ("reilly_muzzle_arc", 0.45, ["ALA_L", "CHE_L", "SUL", "CHE_R", "ALA_R"]),
    ("reilly_orbital_L", 0.50, ["TEMPLE_L", "CAN_OUT_L", "ORBIT_INF_L", "NAS", "ORBIT_INF_R", "CAN_OUT_R", "TEMPLE_R"]),
    ("reilly_mandible_sweep", 0.55, ["TRG_L", "GON_L", "MEN", "GON_R", "TRG_R"]),
    ("reilly_frontal_L", 0.50, ["TEMPLE_L", "TRI", "VTX", "OCC"]),
]

_OUTER_CONTOUR = [
    "TEMPLE_L", "EAR_T_L", "GON_L", "MEN", "GON_R", "EAR_T_R", "TEMPLE_R", "TRI", "VTX",
]


def canonical_landmarks() -> list[Landmark3D]:
    entries = list(_CANONICAL_CENTRAL) + list(_CANONICAL_LEFT)
    mirrored = [
        (name.replace("_L", "_R"), zone, (-x, y, z))
        for name, zone, (x, y, z) in _CANONICAL_LEFT
    ]
    return [
        Landmark3D(id=name, zone=zone, pos=[x, y, z])
        for name, zone, (x, y, z) in entries + mirrored
    ]


def default_chains() -> list[SplineChain]:
    return [
        SplineChain(id=name, tension=tension, landmarkChain=ids)
        for name, tension, ids in _DEFAULT_CHAINS
    ]


def default_rig() -> HeadRig:
    return HeadRig(landmarks3D=canonical_landmarks(), reillySplines=default_chains())


def landmark_map(landmarks: Iterable[Landmark3D]) -> dict[str, list[float]]:
    return {item.id: list(item.pos) for item in landmarks}


def apply_morphs(rig: HeadRig) -> dict[str, Vec]:
    """Apply deterministic, bounded stylisation deltas to the canonical rig."""
    points = landmark_map(rig.landmarks3D)
    morphs = rig.demographicMorphs
    face = morphs.anthropometry
    style = rig.proportions.styleMultipliers
    facs = rig.expressionFACS

    def add(name: str, axis: int, delta: float) -> None:
        if name in points:
            points[name][axis] += delta

    def scale_x(name: str, factor: float) -> None:
        if name in points:
            points[name][0] *= factor

    def between(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))

    # Age: small, bounded cranium/soft-tissue offsets around the adult baseline.
    age_t = between((morphs.ageYears - 28.0) / 72.0, -1.0, 1.0)
    add("VTX", 1, -0.04 * age_t)
    add("MEN", 1, 0.02 * age_t)
    add("SUB", 2, -0.05 * age_t)

    # Sexual dimorphism: broader jaw and brow, never a categorisation of a user.
    add("GON_L", 0, -0.10 * morphs.sexDimorphism)
    add("GON_R", 0, 0.10 * morphs.sexDimorphism)
    add("GLA", 2, 0.04 * morphs.sexDimorphism)

    # Anthropometry inputs are explicit style controls.
    cranial = between(face.cephalicIndex / 0.79 - 1.0, -0.25, 0.35)
    for name in ("VTX", "TRI", "GLA", "EAR_T_L", "EAR_T_R", "TEMPLE_L", "TEMPLE_R"):
        scale_x(name, 1.0 + 0.3 * cranial)
    nasal = between(face.nasalIndex / 0.70 - 1.0, -0.3, 0.5)
    for name in ("PRN", "ALA_L", "ALA_R"):
        scale_x(name, 1.0 + 0.25 * nasal)
    add("PRN", 1, -0.08 * nasal)
    add("MEN", 2, 0.35 * face.prognathismOffsetZ)
    add("SUL", 2, 0.25 * face.prognathismOffsetZ)
    for name in ("ZYG_L", "ZYG_R"):
        add(name, 0, -math.copysign(face.zygomaticBreadthOffset, points[name][0]))
    tilt = math.tan(math.radians(face.canthalTiltDeg))
    for name in ("CAN_OUT_L", "CAN_OUT_R"):
        add(name, 1, -tilt * abs(points[name][0]) * 0.25)
    for name in ("CAN_IN_L", "CAN_IN_R"):
        add(name, 0, math.copysign(0.05 * face.epicanthicFoldWeight, -points[name][0]))

    # Style multipliers, scaled by the caricature setting.
    exaggeration = 1.0 + (style.caricatureExaggerationK - 1.0) * 0.5
    for name in ("EYE_L", "EYE_R", "CAN_IN_L", "CAN_IN_R", "CAN_OUT_L", "CAN_OUT_R"):
        points[name][0] *= 1.0 + (style.eyeWidth - 1.0) * exaggeration
        points[name][1] *= 1.0 + (style.eyeHeight - 1.0) * exaggeration
    for name in ("PRN", "ALA_L", "ALA_R"):
        points[name][0] *= 1.0 + (style.noseWidth - 1.0) * exaggeration
    add("PRN", 1, -0.12 * (style.noseHeight - 1.0) * exaggeration)
    for name in ("CHE_L", "CHE_R", "STO"):
        points[name][0] *= 1.0 + (style.mouthWidth - 1.0) * exaggeration
    for name in ("VTX", "TRI", "OCC"):
        points[name][1] *= style.craniumScale

    # FACS action units: local elastic offsets.
    for name in ("SUPRA_ORBIT_L", "SUPRA_ORBIT_R"):
        add(name, 1, 0.03 * (facs.AU1_innerBrowRaiser + facs.AU2_outerBrowRaiser - facs.AU4_browLowerer))
    for name in ("CHE_L", "CHE_R"):
        add(name, 1, 0.02 * facs.AU6_cheekRaiser)
    add("PRN", 2, 0.03 * facs.AU9_noseWrinkler)
    add("CHE_L", 1, 0.03 * facs.AU12_lipCornerPuller)
    add("CHE_R", 1, 0.03 * facs.AU12_lipCornerPuller)
    add("CHE_L", 0, -0.02 * facs.AU12_lipCornerPuller)
    add("CHE_R", 0, 0.02 * facs.AU12_lipCornerPuller)
    add("CHE_L", 1, -0.03 * facs.AU15_lipCornerDepressor)
    add("CHE_R", 1, -0.03 * facs.AU15_lipCornerDepressor)

    # TMJ hinge: rigid rotation of jaw-zone landmarks about the declared pivot.
    angle = math.radians(rig.loomisScaffold.jawDropDeg + 25.0 * facs.AU26_jawDrop)
    pivot = rig.loomisScaffold.tmjPivot
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    for item in rig.landmarks3D:
        if item.zone != "jaw_hinge":
            continue
        x, y, z = points[item.id]
        dy, dz = y - pivot.y, z - pivot.z
        points[item.id] = [x, pivot.y + dy * cos_a - dz * sin_a, pivot.z + dy * sin_a + dz * cos_a]

    for name, vector in points.items():
        if not all(math.isfinite(value) for value in vector):
            raise GeometryError(f"non-finite landmark after morph: {name}")
    return {name: (vector[0], vector[1], vector[2]) for name, vector in points.items()}


def euler_to_quaternion(yaw: float, pitch: float, roll: float) -> tuple[float, float, float, float]:
    """Intrinsic R = Rz(roll) * Ry(yaw) * Rx(pitch), returned as (w, x, y, z).

    +Y is up (yaw turns left/right around Y), +X is right (pitch nods around X),
    +Z is forward (roll tilts around Z).
    """
    y, p, r = (math.radians(value) * 0.5 for value in (yaw, pitch, roll))
    # (w, x, y, z) order: the cosine is always the scalar component.
    qx = (math.cos(p), math.sin(p), 0.0, 0.0)
    qy = (math.cos(y), 0.0, math.sin(y), 0.0)
    qz = (math.cos(r), 0.0, 0.0, math.sin(r))
    # q = qz * qy * qx
    def mul(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        aw, ax, ay, az = a
        bw, bx, by, bz = b
        return (
            aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
        )

    w, x, yq, z = mul(mul(qz, qy), qx)
    norm = math.sqrt(w * w + x * x + yq * yq + z * z)
    if norm < 1e-9:
        raise GeometryError("degenerate quaternion")
    return w / norm, x / norm, yq / norm, z / norm


def _rotation_matrix(rig: HeadRig) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    w, x, yq, z = euler_to_quaternion(
        rig.pose.eulerDeg.yaw, rig.pose.eulerDeg.pitch, rig.pose.eulerDeg.roll
    )
    return (
        (1 - 2 * (yq * yq + z * z), 2 * (x * yq - w * z), 2 * (x * z + w * yq)),
        (2 * (x * yq + w * z), 1 - 2 * (x * x + z * z), 2 * (yq * z - w * x)),
        (2 * (x * z - w * yq), 2 * (yq * z + w * x), 1 - 2 * (x * x + yq * yq)),
    )


def project_3d(points: dict[str, Vec], rig: HeadRig) -> tuple[dict[str, tuple[float, float]], dict[str, Vec]]:
    """Project 3D landmarks and return both 2D viewport coords and rotated camera-space coords."""
    rotation = _rotation_matrix(rig)
    camera = rig.camera
    viewport = camera.viewport
    # 85 mm is the reference lens. The viewport's scale is pixels per R at the
    # camera's reference plane, so perspective is a divide by (D - Z)/D and the
    # lens only changes magnification — a longer lens enlarges, not shrinks.
    lens_factor = camera.focalLengthMm / 85.0
    focal_px = viewport.scalePxPerR * lens_factor
    distance = camera.distanceOverRadius * rig.loomisScaffold.sphereRadiusR
    perspective = camera.projectionMode == "perspective"
    projected: dict[str, tuple[float, float]] = {}
    cam_coords: dict[str, Vec] = {}
    for name, (px, py, pz) in points.items():
        cx = sum(row[0] * value for row, value in zip(rotation, (px, py, pz)))
        cy = sum(row[1] * value for row, value in zip(rotation, (px, py, pz)))
        cz = sum(row[2] * value for row, value in zip(rotation, (px, py, pz)))
        if perspective:
            denominator = (distance - cz) / distance
            if denominator <= 1e-3:
                raise GeometryError(f"degenerate projection for {name}; camera is inside the rig")
            u = viewport.cx + focal_px * cx / denominator
            v = viewport.cy - focal_px * cy / denominator
        else:
            u = viewport.cx + viewport.scalePxPerR * cx
            v = viewport.cy - viewport.scalePxPerR * cy
        if not (math.isfinite(u) and math.isfinite(v)):
            raise GeometryError(f"non-finite projection for {name}")
        projected[name] = (u, v)
        cam_coords[name] = (cx, cy, cz)
    return projected, cam_coords


def project(points: dict[str, Vec], rig: HeadRig) -> dict[str, tuple[float, float]]:
    """Pinhole or orthographic projection into SVG viewport coordinates."""
    projected, _ = project_3d(points, rig)
    return projected


def project_point_list(pts: list[Vec], rig: HeadRig) -> tuple[list[tuple[float, float]], list[Vec]]:
    """Project an ordered list of 3D points through the rig's active camera."""
    mapping = {f"p{i}": pt for i, pt in enumerate(pts)}
    proj, cam = project_3d(mapping, rig)
    return [proj[f"p{i}"] for i in range(len(pts))], [cam[f"p{i}"] for i in range(len(pts))]


def cranium_limb_points(rig: HeadRig, steps: int = 32) -> list[Vec]:
    """Sample the view-aligned 3D cranial ellipsoid limb matching the R=1 Loomis sphere."""
    rotation = _rotation_matrix(rig)
    # project_3d multiplies by columns of `rotation` (R^T), so camera right & up
    # axes in head space are column 0 and column 1 of `rotation`.
    ux, uy, uz = rotation[0][0], rotation[1][0], rotation[2][0]
    wx, wy, wz = rotation[0][1], rotation[1][1], rotation[2][1]

    r_base = rig.loomisScaffold.sphereRadiusR
    cranial = max(-0.25, min(0.35, rig.demographicMorphs.anthropometry.cephalicIndex / 0.79 - 1.0))
    rx = r_base * (1.0 + 0.3 * cranial)
    ry = r_base * rig.proportions.styleMultipliers.craniumScale
    rz = r_base
    side_x = rig.loomisScaffold.sideSliceOffsetX * (1.0 + 0.3 * cranial)

    out: list[Vec] = []
    for i in range(steps):
        theta = 2.0 * math.pi * i / steps
        c, s = math.cos(theta), math.sin(theta)
        dx = c * ux + s * wx
        dy = c * uy + s * wy
        dz = c * uz + s * wz
        # Flatten gently at the Loomis temporal side planes while keeping the upper dome round.
        px = dx * rx
        if abs(px) > side_x and dy < 0.55:
            px = math.copysign(side_x + (abs(px) - side_x) * 0.15, px)
        py = dy * ry
        pz = dz * rz
        out.append((px, py, pz))
    return out


__all__ = [
    "GeometryError", "apply_morphs", "canonical_landmarks", "cranium_limb_points",
    "default_chains", "default_rig", "euler_to_quaternion", "landmark_map",
    "project", "project_3d", "project_point_list",
]
