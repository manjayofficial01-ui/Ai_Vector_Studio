from __future__ import annotations

import json

import httpx

from app.engines.validation import validate_svg
from tests.conftest import png_bytes


async def _post(client: httpx.AsyncClient, url: str, payload: dict) -> dict:
    response = await client.post(url, json=payload)
    assert response.status_code < 400, response.text
    return response.json()


async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.json()["status"] == "ok"


async def test_full_mock_pipeline(client: httpx.AsyncClient) -> None:
    project = await _post(client, "/api/v1/projects", {"title": "Integration"})
    project_id = project["id"]

    upload = await client.post(
        "/api/v1/images",
        data={"project_id": project_id},
        files={"file": ("sample.png", png_bytes(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    image_id = upload.json()["id"]

    provider = await _post(
        client,
        "/api/v1/providers",
        {
            "name": "Deterministic mock",
            "type": "mock",
            "model_id": "mock-svg-v1",
            "preprocessing_profile": "reference",
        },
    )
    provider_id = provider["id"]
    assert provider["capabilities"]["mock"] is True
    assert provider["api_key_masked"] is None

    generation = await _post(
        client,
        "/api/v1/generations",
        {
            "project_id": project_id,
            "image_id": image_id,
            "provider_id": provider_id,
            "settings": {"mode": "illustration", "auto_repair": True},
        },
    )
    generation_id = generation["id"]

    types: list[str] = []
    deltas = 0
    async with client.stream(
        "GET", f"/api/v1/generations/{generation_id}/events"
    ) as response:
        assert response.status_code == 200
        async for line in response.aiter_lines():
            if line.startswith("event: "):
                types.append(line[7:])
            if line.startswith("data: ") and "generation.delta" in types[-1:]:
                payload = json.loads(line[6:])
                assert payload["seq"] > 0
                assert payload["jobId"] == generation_id
                deltas += 1
            if "generation.completed" in types or "generation.failed" in types:
                break

    assert "job.started" in types
    assert "image.preprocessed" in types
    assert "model.connected" in types
    assert "generation.delta" in types
    assert deltas > 0
    assert "generation.completed" in types

    final = (await client.get(f"/api/v1/generations/{generation_id}")).json()
    assert final["status"] == "completed"
    assert final["svg"]
    assert validate_svg(final["svg"]).valid
    assert "<image" not in final["svg"]
    assert final["take_count"] >= 1

    replay = (await client.get(f"/api/v1/generations/{generation_id}/replay")).json()
    assert replay["frameCount"] == deltas
    assert replay["totalChars"] > 0

    exported = (
        await client.post(
            "/api/v1/export", json={"svg": final["svg"], "format": "svg-compact"}
        )
    ).json()
    assert validate_svg(exported["content"]).valid


async def test_unsafe_svg_rejected_by_api(client: httpx.AsyncClient) -> None:
    payload = {
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" onclick="alert(1)">'
        '<script>alert(2)</script></svg>'
    }
    response = await client.post("/api/v1/svg/validate", json=payload)
    assert response.status_code == 200
    result = response.json()
    assert result["valid"] is True
    assert "script" not in result["sanitized_svg"]
    assert "onclick" not in result["sanitized_svg"]
