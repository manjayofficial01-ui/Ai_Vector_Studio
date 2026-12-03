"""Deterministic standard Loomis-Reilly SVG emission for the Head Geometry Brain.

The emitter writes a fixed element order, fixed numeric precision and a fixed
four-colour studio vocabulary. No clock, random source or host API is
consulted, so the same rig always produces the same bytes.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from app.engines.parametric.geometry import (
    GeometryError,
    Vec,
    apply_morphs,
    cranium_limb_points,
    project_3d,
    project_point_list,
)
from app.engines.parametric.rig import HeadRig
from app.engines.parametric.splines import Point, catmull_rom_path, fmt

_REQUIRED_LANDMARKS = (
    "VTX", "TRI", "GLA", "NAS", "PRN", "SUB", "STO", "SUL", "MEN", "OCC",
    "TEMPLE_L", "TEMPLE_R", "ZYG_L", "ZYG_R", "GON_L", "GON_R",
    "EAR_T_L", "EAR_T_R", "EAR_B_L", "EAR_B_R", "TRG_L", "TRG_R",
    "EYE_L", "EYE_R", "CAN_IN_L", "CAN_IN_R", "CAN_OUT_L", "CAN_OUT_R",
    "SUPRA_ORBIT_L", "SUPRA_ORBIT_R", "ORBIT_INF_L", "ORBIT_INF_R",
    "ALA_L", "ALA_R", "CHE_L", "CHE_R",
)

# Four-colour palette so `color_count=4` certification stays lossless.
_COLOR_FILL = "#f4f1ea"
_COLOR_SHADE = "#dfd8cc"
_COLOR_INK = "#1f2937"
_COLOR_GUIDE = "#2563eb"


@dataclass(frozen=True)
class HeadRender:
    svg: str
    digest: str
    geometry: dict[str, Any]


def rig_digest(rig: HeadRig) -> str:
    canonical = json.dumps(rig.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _convex_hull_2d(pts: list[Point]) -> list[Point]:
    """Andrew's monotone chain 2D convex hull in screen coordinates."""
    unique = sorted({(round(x, 3), round(y, 3)) for x, y in pts})
    if len(unique) <= 2:
        return unique

    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Point] = []
    for p in unique:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper: list[Point] = []
    for p in reversed(unique):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    hull = lower[:-1] + upper[:-1]
    # Filter overly tight neighbor vertices so Catmull-Rom curves stay smooth.
    filtered: list[Point] = []
    for p in hull:
        if not filtered or math.hypot(p[0] - filtered[-1][0], p[1] - filtered[-1][1]) >= 8.0:
            filtered.append(p)
    if len(filtered) >= 2 and math.hypot(filtered[0][0] - filtered[-1][0], filtered[0][1] - filtered[-1][1]) < 8.0:
        filtered.pop()
    return filtered if len(filtered) >= 3 else hull


def _side_slice_ring(rig: HeadRig, side_sign: float, steps: int = 24) -> list[Vec]:
    """3D points around the left (-1) or right (+1) Loomis side-slice circle."""
    cranial = max(-0.25, min(0.35, rig.demographicMorphs.anthropometry.cephalicIndex / 0.79 - 1.0))
    x_plane = side_sign * rig.loomisScaffold.sideSliceOffsetX * (1.0 + 0.3 * cranial)
    r_slice = rig.loomisScaffold.sphereRadiusR * rig.loomisScaffold.sideSliceRadiusRatio * rig.proportions.styleMultipliers.craniumScale
    pts: list[Vec] = []
    for i in range(steps):
        a = 2.0 * math.pi * i / steps
        pts.append((x_plane, r_slice * math.sin(a), r_slice * math.cos(a)))
    return pts


def _brow_latitude_arc(rig: HeadRig, y_val: float, steps: int = 17) -> list[Vec]:
    """Horizontal 3D wrap arc across the front hemisphere at height y_val."""
    r = rig.loomisScaffold.sphereRadiusR
    rad_xz = math.sqrt(max(0.15, r * r - min(r * r * 0.85, y_val * y_val * 0.45)))
    pts: list[Vec] = []
    for i in range(steps):
        # Sweep -68 deg to +68 deg across the facial front (+Z).
        theta = math.radians(-68.0 + (136.0 * i) / (steps - 1))
        pts.append((rad_xz * math.sin(theta), y_val, rad_xz * math.cos(theta)))
    return pts


def _eye_svg(
    id_prefix: str,
    can_in: Point,
    eye_c: Point,
    can_out: Point,
    supra: Point,
    infra: Point,
    facing: float,
) -> list[str]:
    """Emit upper/lower lid curve and foreshortened iris for one eye."""
    if facing < -0.15:
        return []
    width = math.hypot(can_out[0] - can_in[0], can_out[1] - can_in[1])
    if width < 3.0:
        return []
    # Keep eye height proportional to projected eye opening.
    open_h = max(3.5, min(width * 0.34, abs(infra[1] - supra[1]) * 0.30))
    mid_x = 0.5 * (can_in[0] + can_out[0])
    mid_y = 0.5 * (can_in[1] + can_out[1])
    upper = catmull_rom_path([can_in, (mid_x, mid_y - open_h * 0.72), can_out], tension=0.5)
    lower = catmull_rom_path([can_in, (mid_x, mid_y + open_h * 0.52), can_out], tension=0.5)
    rx = max(2.0, min(open_h * 0.75, width * 0.22) * max(0.35, facing))
    ry = max(2.2, min(open_h * 0.75, width * 0.22))
    return [
        f'<path id="{id_prefix}-upper" d="{upper}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.8" stroke-linecap="round" />',
        f'<path id="{id_prefix}-lower" d="{lower}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.1" stroke-linecap="round" opacity="0.7" />',
        f'<ellipse id="{id_prefix}-iris" cx="{fmt(eye_c[0])}" cy="{fmt(eye_c[1])}" rx="{fmt(rx)}" ry="{fmt(ry)}" fill="{_COLOR_INK}" opacity="0.85" />',
    ]


def _ear_svg(
    id_prefix: str,
    ear_t: Point,
    trg: Point,
    ear_b: Point,
    side_sign: float,
    cam_x: float,
    cam_z: float,
) -> list[str]:
    """Emit anatomical C-curve ear when the corresponding side is not occluded behind the head."""
    # Hidden when rotated behind the head midplane; visible on the near/profile side or frontal edge.
    if cam_z < -0.08:
        return []
    if side_sign * cam_x < 0.25 and cam_z < 0.25:
        return []
    dx = trg[0] - 0.5 * (ear_t[0] + ear_b[0])
    dy = trg[1] - 0.5 * (ear_t[1] + ear_b[1])
    # Ensure ear helix bows outward away from the facial centerline.
    outward_x = side_sign * max(6.0, abs(dx) * 1.35)
    outer_mid = (0.5 * (ear_t[0] + ear_b[0]) + outward_x * 0.45, 0.5 * (ear_t[1] + ear_b[1]) + dy * 0.8)
    d = catmull_rom_path([ear_t, outer_mid, ear_b], tension=0.5)
    return [
        f'<path id="{id_prefix}-auricle" d="{d}" fill="{_COLOR_SHADE}" stroke="{_COLOR_INK}" stroke-width="1.6" stroke-linecap="round" />',
    ]


def _mirror_id(name: str) -> str:
    if name.endswith("_L"):
        return name[:-2] + "_R"
    if name.endswith("_R"):
        return name[:-2] + "_L"
    return name


def render_head(rig: HeadRig) -> HeadRender:
    """Render a certified-ready standard Loomis-Reilly SVG from a validated rig."""
    points = apply_morphs(rig)
    projected, cam_coords = project_3d(points, rig)
    missing = [name for name in _REQUIRED_LANDMARKS if name not in projected]
    if missing:
        raise GeometryError("head rig is missing required canonical landmarks: " + ", ".join(missing))

    viewport = rig.camera.viewport
    text_label = escape(rig.rigId)
    aria_label = quoteattr(f"Parametric head {rig.rigId}")
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {viewport.width} {viewport.height}" '
        f'width="{viewport.width}" height="{viewport.height}" '
        f'id="node-svg-1" role="img" aria-label={aria_label}>',
        '<title id="node-title-1">Parametric human head</title>',
        f'<desc id="node-desc-1">Deterministic Loomis-Reilly construction from rig {text_label}. '
        "Stylised geometry, not an identity inference.</desc>",
    ]

    # 1. Neck column: 3D cylinder silhouette adapted to camera yaw so profile and frontal views stay natural.
    neck_y_bot = points["MEN"][1] - 0.38
    neck_rx, neck_rz = 0.35, 0.33
    neck_center_z = -0.20
    neck_ring_top = [
        (neck_rx * math.cos(a), -0.35, neck_center_z + neck_rz * math.sin(a))
        for a in (2.0 * math.pi * i / 16 for i in range(16))
    ]
    neck_ring_bot = [
        (neck_rx * math.cos(a), neck_y_bot, neck_center_z + 0.04 + neck_rz * math.sin(a))
        for a in (2.0 * math.pi * i / 16 for i in range(16))
    ]
    top_2d, _ = project_point_list(neck_ring_top, rig)
    bot_2d, _ = project_point_list(neck_ring_bot, rig)
    top_left = min(top_2d, key=lambda p: p[0])
    top_right = max(top_2d, key=lambda p: p[0])
    bot_left = min(bot_2d, key=lambda p: p[0])
    bot_right = max(bot_2d, key=lambda p: p[0])
    bot_mid, _ = project_point_list([(0.0, neck_y_bot - 0.06, neck_center_z + neck_rz)], rig)
    neck_d = (
        f"M{fmt(top_left[0])},{fmt(top_left[1])} "
        f"L{fmt(bot_left[0])},{fmt(bot_left[1])} "
        f"Q{fmt(bot_mid[0][0])},{fmt(bot_mid[0][1])} {fmt(bot_right[0])},{fmt(bot_right[1])} "
        f"L{fmt(top_right[0])},{fmt(top_right[1])} Z"
    )
    parts.append('<g id="neck-column">')
    parts.append(f'<path id="neck-fill" d="{neck_d}" fill="{_COLOR_SHADE}" stroke="{_COLOR_INK}" stroke-width="1.8" stroke-linejoin="round" />')
    parts.append("</g>")

    # 2. Outer head silhouette: 2D outer envelope of 3D cranial dome + jaw/cheek landmarks.
    cranium_2d, _ = project_point_list(cranium_limb_points(rig, steps=32), rig)
    jaw_names = (
        "VTX", "OCC", "TRI", "GLA",
        "TEMPLE_L", "TEMPLE_R", "ZYG_L", "ZYG_R",
        "GON_L", "GON_R", "MEN", "EAR_T_L", "EAR_T_R", "EAR_B_L", "EAR_B_R",
    )
    hull = _convex_hull_2d(cranium_2d + [projected[name] for name in jaw_names])
    contour = catmull_rom_path(
        hull,
        tension=rig.proportions.styleMultipliers.jawBezierTension,
        closed=True,
    )
    parts.append(f'<g id="head-silhouette" fill="{_COLOR_FILL}" stroke="{_COLOR_INK}" stroke-width="2.2">')
    parts.append(f'<path id="outer-contour" d="{contour}" />')

    # Subtle cheekbone-to-chin jaw plane line on the camera-visible jawline.
    jaw_path = catmull_rom_path(
        [projected["EAR_B_L"], projected["GON_L"], projected["MEN"], projected["GON_R"], projected["EAR_B_R"]],
        tension=0.5,
    )
    parts.append(f'<path id="jawline-plane" d="{jaw_path}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.4" opacity="0.55" />')
    parts.append("</g>")

    # 3. Standard Loomis construction guides (side-slice planes, center-line, brow/eye arcs).
    parts.append(f'<g id="loomis-guides" fill="none" stroke="{_COLOR_GUIDE}" stroke-width="1.2" opacity="0.45">')
    for side_label, side_sign in (("L", -1.0), ("R", 1.0)):
        ring_2d, ring_cam = project_point_list(_side_slice_ring(rig, side_sign), rig)
        avg_z = sum(pt[2] for pt in ring_cam) / len(ring_cam)
        ring_d = catmull_rom_path(ring_2d, tension=0.5, closed=True)
        op = "0.55" if avg_z >= -0.05 else "0.18"
        parts.append(f'<path id="loomis-slice-{side_label}" d="{ring_d}" stroke-dasharray="5,4" opacity="{op}" />')
        parts.append(
            f'<line id="loomis-cross-h-{side_label}" x1="{fmt(ring_2d[12][0])}" y1="{fmt(ring_2d[12][1])}" '
            f'x2="{fmt(ring_2d[0][0])}" y2="{fmt(ring_2d[0][1])}" opacity="{op}" />'
        )
        parts.append(
            f'<line id="loomis-cross-v-{side_label}" x1="{fmt(ring_2d[6][0])}" y1="{fmt(ring_2d[6][1])}" '
            f'x2="{fmt(ring_2d[18][0])}" y2="{fmt(ring_2d[18][1])}" opacity="{op}" />'
        )

    # Sagittal center-line from crown down to chin.
    sagittal = catmull_rom_path(
        [projected[n] for n in ("VTX", "TRI", "GLA", "NAS", "PRN", "SUB", "STO", "SUL", "MEN")],
        tension=0.5,
    )
    parts.append(f'<path id="sagittal-centerline" d="{sagittal}" stroke-dasharray="4,3" />')

    # Brow & eye-line horizontal wrap arcs across the facial front.
    brow_arc_2d, _ = project_point_list(_brow_latitude_arc(rig, points["GLA"][1]), rig)
    eye_arc_2d, _ = project_point_list(_brow_latitude_arc(rig, 0.5 * (points["EYE_L"][1] + points["EYE_R"][1])), rig)
    parts.append(f'<path id="brow-wrap-arc" d="{catmull_rom_path(brow_arc_2d, tension=0.5)}" stroke-dasharray="4,3" />')
    parts.append(f'<path id="eye-wrap-arc" d="{catmull_rom_path(eye_arc_2d, tension=0.5)}" stroke-dasharray="3,3" />')
    parts.append("</g>")

    # 4. Reilly anatomical rhythms (symmetrical across L/R).
    parts.append(f'<g id="reilly-rhythms" fill="none" stroke="{_COLOR_GUIDE}" stroke-width="1.15" opacity="0.38">')
    for chain in rig.reillySplines:
        path = catmull_rom_path([projected[name] for name in chain.landmarkChain], tension=chain.tension)
        parts.append(f'<path id={quoteattr(chain.id)} d="{path}" />')
        if chain.symmetricMirror or chain.id.endswith("_L"):
            mirrored_names = [_mirror_id(name) for name in chain.landmarkChain]
            if mirrored_names != list(chain.landmarkChain) and all(n in projected for n in mirrored_names):
                m_path = catmull_rom_path([projected[name] for name in mirrored_names], tension=chain.tension)
                parts.append(f'<path id={quoteattr(chain.id + "_mirror")} d="{m_path}" />')
    parts.append("</g>")

    # 5. Anatomical facial features (brows, eyes, nose, mouth, ears).
    parts.append('<g id="facial-features">')
    # Determine view facing via projected nose/glabella forward vector.
    front_x = cam_coords["GLA"][0]
    front_z = cam_coords["GLA"][2]
    face_dir = math.atan2(front_x, max(1e-4, front_z))
    l_facing = max(0.0, math.cos(face_dir + 0.35))
    r_facing = max(0.0, math.cos(face_dir - 0.35))

    # Eyebrows (smooth anatomical brow arch above the orbital rim)
    for side in ("L", "R"):
        ci = projected[f"CAN_IN_{side}"]
        so = projected[f"SUPRA_ORBIT_{side}"]
        co = projected[f"CAN_OUT_{side}"]
        b_start = (ci[0], 0.55 * ci[1] + 0.45 * so[1])
        b_mid = (0.35 * ci[0] + 0.45 * so[0] + 0.20 * co[0], 0.85 * so[1] + 0.15 * co[1])
        b_end = (co[0], 0.45 * co[1] + 0.55 * so[1])
        brow_d = catmull_rom_path([b_start, b_mid, b_end], tension=0.5)
        parts.append(
            f'<path id="eyebrow-{side}" d="{brow_d}" fill="none" stroke="{_COLOR_INK}" stroke-width="2.1" stroke-linecap="round" />'
        )

    # Eyes
    parts.extend(
        _eye_svg(
            "eye-L",
            projected["CAN_IN_L"],
            projected["EYE_L"],
            projected["CAN_OUT_L"],
            projected["SUPRA_ORBIT_L"],
            projected["ORBIT_INF_L"],
            l_facing,
        )
    )
    parts.extend(
        _eye_svg(
            "eye-R",
            projected["CAN_IN_R"],
            projected["EYE_R"],
            projected["CAN_OUT_R"],
            projected["SUPRA_ORBIT_R"],
            projected["ORBIT_INF_R"],
            r_facing,
        )
    )

    # Nose bridge, tip & nostrils
    nose_bridge = catmull_rom_path([projected["GLA"], projected["NAS"], projected["PRN"], projected["SUB"]], tension=0.5)
    nostril_base = catmull_rom_path([projected["ALA_L"], projected["PRN"], projected["ALA_R"]], tension=0.45)
    parts.append(f'<path id="nose-bridge" d="{nose_bridge}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.8" stroke-linecap="round" />')
    parts.append(f'<path id="nose-wings" d="{nostril_base}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.5" stroke-linecap="round" />')

    # Mouth & lips (responding to jaw drop)
    sto_pt = projected["STO"]
    sul_pt = projected["SUL"]
    jaw_gap = max(0.0, (rig.loomisScaffold.jawDropDeg + 25.0 * rig.expressionFACS.AU26_jawDrop) * 0.25)
    upper_lip = catmull_rom_path(
        [projected["CHE_L"], (sto_pt[0], sto_pt[1] - 2.0), projected["CHE_R"]],
        tension=0.5,
    )
    lower_lip = catmull_rom_path(
        [projected["CHE_L"], (sto_pt[0], sto_pt[1] + 3.0 + jaw_gap), projected["CHE_R"]],
        tension=0.5,
    )
    chin_shadow = catmull_rom_path(
        [(0.5 * (projected["CHE_L"][0] + sul_pt[0]), sul_pt[1]), sul_pt, (0.5 * (projected["CHE_R"][0] + sul_pt[0]), sul_pt[1])],
        tension=0.5,
    )
    parts.append(f'<path id="mouth-upper" d="{upper_lip}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.9" stroke-linecap="round" />')
    parts.append(f'<path id="mouth-lower" d="{lower_lip}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.4" stroke-linecap="round" opacity="0.8" />')
    parts.append(f'<path id="mentolabial-crease" d="{chin_shadow}" fill="none" stroke="{_COLOR_INK}" stroke-width="1.1" stroke-linecap="round" opacity="0.45" />')

    # Ears
    parts.extend(
        _ear_svg(
            "ear-L",
            projected["EAR_T_L"],
            projected["TRG_L"],
            projected["EAR_B_L"],
            -1.0,
            cam_coords["TRG_L"][0],
            cam_coords["TRG_L"][2],
        )
    )
    parts.extend(
        _ear_svg(
            "ear-R",
            projected["EAR_T_R"],
            projected["TRG_R"],
            projected["EAR_B_R"],
            1.0,
            cam_coords["TRG_R"][0],
            cam_coords["TRG_R"][2],
        )
    )
    parts.append("</g>")

    # 6. Crisp subtle landmark anchors.
    parts.append(f'<g id="landmarks" fill="{_COLOR_GUIDE}" opacity="0.6">')
    for name in sorted(projected):
        u, v = projected[name]
        circle_id = quoteattr("lm-" + name)
        parts.append(f'<circle id={circle_id} cx="{fmt(u)}" cy="{fmt(v)}" r="1.4" />')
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
