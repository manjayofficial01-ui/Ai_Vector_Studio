from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image, ImageDraw

from app.engines.assurance import assure
from app.engines.ingestion import ingest_image
from app.engines.preprocessing import preprocess_image
from app.engines.prompting import build_prompts
from app.engines.providers import bootstrap as bootstrap_module
from app.engines.scene import build_visual_guide
from app.engines.svg_security import parse_xml, sanitize_svg
from app.engines.tracer import trace_image_to_svg
from app.engines.validation import validate_svg
from app.models.schemas import Capabilities, GenerationSettings


def _sample_portrait_file(path: Path, width: int = 120, height: int = 200) -> Path:
    img = Image.new("RGB", (width, height), (235, 228, 212))
    draw = ImageDraw.Draw(img)
    draw.ellipse((20, 45, 100, 125), fill=(224, 110, 30))
    draw.polygon([(60, 15), (25, 55), (75, 50)], fill=(25, 70, 35))
    draw.rectangle((56, 20, 64, 50), fill=(70, 95, 40))
    img.save(path, format="PNG")
    return path


def _png_bytes(width: int = 120, height: int = 200) -> bytes:
    img = Image.new("RGB", (width, height), (235, 228, 212))
    draw = ImageDraw.Draw(img)
    draw.ellipse((20, 45, 100, 125), fill=(224, 110, 30))
    draw.polygon([(60, 15), (25, 55), (75, 50)], fill=(25, 70, 35))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_tracer_preserves_exact_aspect_and_cubic_curves(tmp_path: Path) -> None:
    img_path = _sample_portrait_file(tmp_path / "botanical.png", 120, 200)
    svg = trace_image_to_svg(img_path, GenerationSettings(mode="illustration"))

    sanitized = sanitize_svg(svg)
    assert not sanitized.errors
    assert sanitized.svg is not None

    root = parse_xml(sanitized.svg)
    assert root.get("viewBox") == "0 0 120 200"
    assert root.get("width") == "120"
    assert root.get("height") == "200"
    assert "C" in sanitized.svg  # smooth cubic Bezier curves emitted


def test_tracer_respects_transparent_background_and_palette_limit(tmp_path: Path) -> None:
    img_path = _sample_portrait_file(tmp_path / "shape.png", 100, 140)
    settings = GenerationSettings(
        mode="precision",
        color_mode="max",
        color_count=4,
        background_treatment="transparent",
    )
    svg = trace_image_to_svg(img_path, settings)
    sanitized = sanitize_svg(svg)
    assert not sanitized.errors and sanitized.svg is not None
    assert 'id="background"' not in sanitized.svg

    outcome = assure(sanitized.svg, settings, reference_path=str(img_path))
    assert outcome.certificate.colors.opaque <= 4
    assert outcome.certificate.vector.true_vector is True


def test_aspect_preprocess_preserves_dimensions_without_gray_bars() -> None:
    image = ingest_image(_png_bytes(107, 192), "tall.png")
    result = preprocess_image(image, "img-aspect", "aspect")
    assert result.metadata.offset_x == 0
    assert result.metadata.offset_y == 0
    assert result.metadata.processed_width == 107
    assert result.metadata.processed_height == 192
    assert result.metadata.feature_width == 107
    assert result.metadata.feature_height == 192


def test_prompt_grounds_vlm_with_exact_viewbox_and_spatial_guide(tmp_path: Path) -> None:
    img_path = _sample_portrait_file(tmp_path / "tall.png", 108, 192)
    image = ingest_image(img_path.read_bytes(), "tall.png")
    processed = preprocess_image(image, "img-guide", "aspect")
    guide = build_visual_guide(img_path, processed.metadata)

    assert 'viewBox="0 0 108 192"' in guide
    assert "4x4 spatial mean colors" in guide

    bundle = build_prompts(
        GenerationSettings(mode="precision"),
        Capabilities(image_input=True, streaming=True),
        metadata=processed.metadata,
        visual_guide=guide,
    )
    assert 'viewBox="0 0 108 192"' in bundle.user_prompt
    assert "4x4 spatial mean colors" in bundle.user_prompt
    assert "blur(...)" in bundle.user_prompt


def test_bootstrap_builtin_seeds_tracer_and_upgrades_xkiro_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.models.schemas import ProviderOut

    xkiro_old = ProviderOut(
        id="prov_xkiro",
        name="xKiro · Qwen3.8 Omni Flash (free)",
        type="openai-compatible",
        base_url="https://api.xkiro.com/v1",
        model_id="qwen/qwen3.8-omni-flash:free",
        api_key_masked="***",
        api_key_env="XKIRO_API_KEY",
        timeout_seconds=120.0,
        system_prompt=None,
        preprocessing_profile="reference",
        extra={"source": "xkiro-env-bootstrap"},
        capabilities=Capabilities(),
        created_at="2026-12-03T00:00:00Z",
        updated_at="2026-12-03T00:00:00Z",
    )
    created: list[dict[str, Any]] = []
    updated: list[tuple[str, dict[str, Any]]] = []

    monkeypatch.setattr(
        bootstrap_module.repo,
        "list_providers",
        lambda: asyncio.sleep(0, result=[xkiro_old]),
    )

    async def fake_create(data: dict[str, Any]) -> None:
        created.append(data)

    async def fake_update(pid: str, changes: dict[str, Any]) -> None:
        updated.append((pid, changes))

    monkeypatch.setattr(bootstrap_module.repo, "create_provider", fake_create)
    monkeypatch.setattr(bootstrap_module.repo, "update_provider", fake_update)

    asyncio.run(bootstrap_module.bootstrap_builtin_providers())

    assert len(created) == 1
    assert created[0]["type"] == "local-tracer"
    assert created[0]["preprocessing_profile"] == "aspect"
    assert updated == [("prov_xkiro", {"preprocessing_profile": "aspect"})]


async def test_local_tracer_full_api_pipeline(client: httpx.AsyncClient) -> None:
    project = (await client.post("/api/v1/projects", json={"title": "Tracer"})).json()
    upload = await client.post(
        "/api/v1/images",
        data={"project_id": project["id"]},
        files={"file": ("botanical.png", _png_bytes(108, 192), "image/png")},
    )
    assert upload.status_code == 201
    image_id = upload.json()["id"]

    provider_resp = await client.post(
        "/api/v1/providers",
        json={
            "name": "Local Precision Tracer",
            "type": "local-tracer",
            "model_id": "cubic-bezier-v1",
            "preprocessing_profile": "aspect",
        },
    )
    assert provider_resp.status_code == 201, provider_resp.text
    provider = provider_resp.json()
    assert provider["capabilities"]["mock"] is False

    test_resp = await client.post(
        "/api/v1/providers/test",
        json={"type": "local-tracer"},
    )
    assert test_resp.status_code == 200
    assert test_resp.json()["ok"] is True

    gen = (
        await client.post(
            "/api/v1/generations",
            json={
                "project_id": project["id"],
                "image_id": image_id,
                "provider_id": provider["id"],
                "settings": {"mode": "precision", "color_mode": "max", "color_count": 6},
            },
        )
    ).json()

    async with client.stream("GET", f"/api/v1/generations/{gen['id']}/events") as stream:
        assert stream.status_code == 200
        async for line in stream.aiter_lines():
            if "generation.completed" in line or "generation.failed" in line:
                break

    final = (await client.get(f"/api/v1/generations/{gen['id']}")).json()
    assert final["status"] == "completed"
    assert validate_svg(final["svg"]).valid
    root = parse_xml(final["svg"])
    assert root.get("viewBox") == "0 0 108 192"
    assert final["certificate"]["vector"]["true_vector"] is True
    assert final["certificate"]["colors"]["opaque"] <= 6
