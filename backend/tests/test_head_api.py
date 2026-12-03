"""API contract tests for the certified parametric render endpoint (APP-027)."""

from __future__ import annotations

import httpx
import pytest

from app.config import settings
from app.engines.provenance import PROVENANCE_ID, read_metadata
from app.engines.svg_security import sanitize_svg
from app.engines.validation import validate_svg


async def _rig(client: httpx.AsyncClient) -> dict:
    response = await client.get("/api/v1/head/default")
    assert response.status_code == 200
    return response.json()


async def test_default_rig_has_one_source_of_truth(client: httpx.AsyncClient) -> None:
    rig = await _rig(client)
    assert rig["schemaVersion"] == "1.0.0"
    assert len(rig["landmarks3D"]) == 36
    assert len(rig["reillySplines"]) == 6
    assert "quaternion" not in rig["pose"]


async def test_head_render_returns_measured_certificate(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "xkiro_api_key", "sk-head-secret")
    rig = await _rig(client)
    response = await client.post(
        "/api/v1/head/render",
        json={
            "rig": rig,
            "settings": {"color_mode": "max", "color_count": 4, "optimize_preset": "balanced"},
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["digest"].startswith("sha256:")
    assert payload["geometry"]["landmarkCount"] == 36
    assert payload["certificate"]["colors"]["actual"] <= 4
    assert payload["certificate"]["palette"]["after_actual"] == payload["certificate"]["colors"]["actual"]
    assert 'role="img"' in payload["svg"]
    assert "<title" in payload["svg"] and "<desc" in payload["svg"]
    assert validate_svg(payload["svg"], repair=True).valid
    checked = sanitize_svg(payload["svg"])
    assert checked.errors == []
    assert checked.svg == payload["svg"]
    provenance = read_metadata(payload["svg"], PROVENANCE_ID)
    assert provenance is not None
    assert provenance["mode"] == "parametric-head"
    assert provenance["generationId"] == payload["digest"]
    assert "sk-head-secret" not in response.text


async def test_head_render_is_repeatable_and_creates_no_generation(client: httpx.AsyncClient) -> None:
    rig = await _rig(client)
    body = {"rig": rig, "settings": {"color_mode": "unlimited"}}
    first = await client.post("/api/v1/head/render", json=body)
    second = await client.post("/api/v1/head/render", json=body)
    assert first.status_code == second.status_code == 200
    assert first.json()["svg"] == second.json()["svg"]
    assert first.json()["certificate"] == second.json()["certificate"]
    generations = await client.get("/api/v1/generations")
    assert generations.json() == []


async def test_head_render_rejects_unsafe_rig_id(client: httpx.AsyncClient) -> None:
    rig = await _rig(client)
    rig["rigId"] = 'evil" onload="alert(1)'
    response = await client.post("/api/v1/head/render", json={"rig": rig})
    assert response.status_code == 422
    assert "<svg" not in response.text


async def test_head_render_rejects_unrenderable_rig(client: httpx.AsyncClient) -> None:
    rig = await _rig(client)
    rig["reillySplines"][0]["landmarkChain"] = ["VTX", "NO_SUCH_LANDMARK"]
    response = await client.post("/api/v1/head/render", json={"rig": rig})
    assert response.status_code == 422

    rig = await _rig(client)
    rig["camera"]["distanceOverRadius"] = 2.0
    for landmark in rig["landmarks3D"]:
        if landmark["id"] == "VTX":
            landmark["pos"][2] = 10.0
    response = await client.post("/api/v1/head/render", json={"rig": rig})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
