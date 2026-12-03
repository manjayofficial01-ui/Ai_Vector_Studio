"""Kernel tests for the Head Geometry Brain (APP-026)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.engines.parametric import (
    GeometryError,
    canonical_landmarks,
    default_rig,
    render_head,
)
from app.engines.parametric.geometry import apply_morphs, project
from app.engines.parametric.rig import HeadRig, Landmark3D, SplineChain
from app.engines.parametric.splines import bezier_segments, catmull_rom_path
from app.engines.svg_security import sanitize_svg
from app.engines.validation import validate_svg


def test_default_rig_is_canonical_and_bounded() -> None:
    rig = default_rig()
    by_id = {item.id: item.pos for item in rig.landmarks3D}
    assert len(by_id) == 36
    assert len(rig.reillySplines) == 6
    height = by_id["VTX"][1] - by_id["MEN"][1]
    eye_fraction = (by_id["VTX"][1] - by_id["EYE_L"][1]) / height
    assert eye_fraction == pytest.approx(0.5, abs=1e-4)
    assert abs(by_id["CAN_IN_L"][0] - by_id["ALA_L"][0]) < 0.04 * height


def test_diff_leaves_canonical_geometry_unchanged() -> None:
    rig = default_rig()
    plain = render_head(rig)
    rig.goldenRatioOverlay.enabled = True
    rig.goldenRatioOverlay.showDecagonMask = True
    assert render_head(rig).svg == plain.svg
    assert plain.geometry["landmarkCount"] == 36


def test_render_is_deterministic_and_pose_sensitive() -> None:
    rig = default_rig()
    first = render_head(rig)
    assert render_head(rig).svg == first.svg
    assert render_head(rig).digest == first.digest
    rig.pose.eulerDeg.yaw = 20.0
    assert render_head(rig).svg != first.svg


def test_emitted_svg_is_a_sanitizer_fixed_point() -> None:
    svg = render_head(default_rig()).svg
    checked = sanitize_svg(svg)
    assert checked.errors == []
    assert checked.svg == svg
    assert validate_svg(svg, repair=True).valid


def test_morphs_are_bounded_and_finite() -> None:
    rig = default_rig()
    rig.demographicMorphs.ageYears = 72
    rig.demographicMorphs.sexDimorphism = 1
    rig.expressionFACS.AU26_jawDrop = 1
    rig.loomisScaffold.jawDropDeg = 30
    points = apply_morphs(rig)
    assert all(math.isfinite(value) for vector in points.values() for value in vector)
    assert all(-10 <= value <= 10 for vector in points.values() for value in vector)


def test_degenerate_projection_is_rejected() -> None:
    rig = default_rig()
    rig.camera.distanceOverRadius = 2.0
    for landmark in rig.landmarks3D:
        if landmark.id == "VTX":
            landmark.pos[2] = 10.0
    with pytest.raises(GeometryError):
        project(apply_morphs(rig), rig)


def test_unknown_landmark_in_chain_is_rejected() -> None:
    rig = default_rig()
    with pytest.raises(ValidationError, match="unknown landmark"):
        HeadRig(
            landmarks3D=canonical_landmarks(),
            reillySplines=[SplineChain(id="bad", landmarkChain=["VTX", "NO_SUCH_LANDMARK"])],
        )


def test_non_finite_input_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Landmark3D(id="BAD", pos=[0.0, float("nan"), 0.0])


def test_spline_control_handles_are_c1_continuous() -> None:
    chain = [(0.0, 0.0), (1.0, 2.0), (2.0, 0.0), (3.0, 2.0)]
    segments = bezier_segments(chain, tension=0.5)
    assert len(segments) == 3
    for left, right in zip(segments, segments[1:]):
        knot = left[3]
        assert knot == right[0]
        incoming = (knot[0] - left[2][0], knot[1] - left[2][1])
        outgoing = (right[1][0] - knot[0], right[1][1] - knot[1])
        assert incoming == pytest.approx(outgoing)
    assert catmull_rom_path(chain).startswith("M0,0 C")


def test_brain_has_no_host_or_transport_imports() -> None:
    forbidden = ("fastapi", "app.api", "app.db", "PIL", "requests", "datetime", "random")
    root = Path(__file__).parents[1] / "app" / "engines" / "parametric"
    for source in root.glob("*.py"):
        tree = source.read_text(encoding="utf-8")
        for name in forbidden:
            assert f"import {name}" not in tree, f"{source.name} imports {name}"
