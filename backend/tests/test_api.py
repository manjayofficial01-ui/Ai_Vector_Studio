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


async def _await_generation(client: httpx.AsyncClient, generation_id: str) -> None:
    """Consume the SSE stream so the background job can finish."""
    async with client.stream(
        "GET", f"/api/v1/generations/{generation_id}/events"
    ) as response:
        assert response.status_code == 200
        async for line in response.aiter_lines():
            if "generation.completed" in line or "generation.failed" in line:
                break


async def test_generation_certificate_and_export_provenance(client: httpx.AsyncClient) -> None:
    project = await _post(client, "/api/v1/projects", {"title": "Assured"})
    upload = await client.post(
        "/api/v1/images",
        data={"project_id": project["id"]},
        files={"file": ("sample.png", png_bytes(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    image = upload.json()
    provider = await _post(
        client,
        "/api/v1/providers",
        {
            "name": "Mock with credential",
            "type": "mock",
            "model_id": "mock-svg-v1",
            "api_key": "sk-secret-must-never-export",
        },
    )
    generated = await _post(
        client,
        "/api/v1/generations",
        {
            "project_id": project["id"],
            "image_id": image["id"],
            "provider_id": provider["id"],
            "settings": {
                "mode": "illustration",
                "color_mode": "max",
                "color_count": 3,
                "optimize_preset": "balanced",
                "accessible": True,
            },
        },
    )
    generation_id = generated["id"]
    await _await_generation(client, generation_id)

    final = (await client.get(f"/api/v1/generations/{generation_id}")).json()
    assert final["status"] == "completed"
    certificate = final["certificate"]
    assert certificate["schema"] == "vector-studio/artifact/1"
    assert certificate["palette"]["after_opaque"] <= 3
    assert certificate["colors"]["opaque"] == certificate["palette"]["after_opaque"]
    assert certificate["fidelity"] is not None
    assert final["settings"]["color_count"] == 3
    assert "role=\"img\"" in final["svg"]
    from app.engines.svg_security import parse_xml

    root = parse_xml(final["svg"])
    assert any(element.tag.endswith("title") for element in root)
    assert any(element.tag.endswith("desc") for element in root)

    exported = (
        await client.post(
            "/api/v1/export",
            json={"svg": final["svg"], "format": "svg", "generation_id": generation_id},
        )
    ).json()["content"]
    assert '<metadata id="vs-provenance"' in exported
    assert '<metadata id="vs-certificate"' in exported
    assert f'"generationId": "{generation_id}"' in exported
    assert "sk-secret-must-never-export" not in exported

    lean = (
        await client.post(
            "/api/v1/export",
            json={"svg": final["svg"], "format": "svg-compact", "generation_id": generation_id},
        )
    ).json()["content"]
    assert "vs-provenance" not in lean
    assert "vs-certificate" not in lean

    project_export = (
        await client.post(
            "/api/v1/export",
            json={
                "svg": final["svg"],
                "format": "project",
                "project": {"title": "Assured"},
                "generation_id": generation_id,
            },
        )
    ).json()["content"]
    assert "sk-secret-must-never-export" not in project_export
    assert f'"generationId": "{generation_id}"' in project_export


async def test_colour_mode_without_count_is_rejected(client: httpx.AsyncClient) -> None:
    project = await _post(client, "/api/v1/projects", {"title": "Invalid settings"})
    upload = await client.post(
        "/api/v1/images",
        data={"project_id": project["id"]},
        files={"file": ("sample.png", png_bytes(), "image/png")},
    )
    provider = await _post(
        client,
        "/api/v1/providers",
        {"name": "Mock", "type": "mock", "model_id": "mock-svg-v1"},
    )
    response = await client.post(
        "/api/v1/generations",
        json={
            "project_id": project["id"],
            "image_id": upload.json()["id"],
            "provider_id": provider["id"],
            "settings": {"color_mode": "max"},
        },
    )
    assert response.status_code == 422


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
