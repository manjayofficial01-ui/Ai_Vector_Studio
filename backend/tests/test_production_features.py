"""Production print/cut features added for the 5 Dec 2026 review (4.4, 4.6)."""

from __future__ import annotations

import base64
import struct

from app.engines.exporting import build_export
from app.engines.preflight import run_preflight
from app.engines.spot_colors import apply_spot_colors, ase_bytes
from app.models.schemas import SpotColor


def test_spot_colour_mapping_adds_named_ink_and_metadata():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" '
        'viewBox="0 0 100 100"><rect width="100" height="100" fill="#fe0101"/></svg>'
    )
    result = apply_spot_colors(
        svg,
        [SpotColor(name="Brand red", hex="#ff0000", pantone="PANTONE 186 C")],
        tolerance=1.0,
    )
    assert result.divergence is None
    assert result.matched >= 1
    assert 'data-ink="PANTONE 186 C"' in result.svg
    assert "vs-separations" in result.svg
    assert result.swatches[0]["uses"] >= 1


def test_preflight_reports_production_blockers():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">'
        '<path d="M10 10 L90 10" stroke="#000" stroke-width="0.1" fill="none"/>'
        '<text x="10" y="50">Hello</text>'
        '<image href="#missing" width="10" height="10"/>'
        "</svg>"
    )
    report = run_preflight(svg, min_stroke_mm=0.25, min_gap_mm=1.0, max_colors=2)
    codes = {issue.code for issue in report.issues}
    assert not report.ok
    assert "open-paths" in codes
    assert "min-stroke" in codes
    assert "text-not-outlined" in codes
    assert "raster-content" in codes


def test_ase_export_has_valid_header_and_spot_blocks():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<rect width="10" height="10" fill="#ff0000" data-ink="PANTONE 186 C"/>'
        "</svg>"
    )
    payload = ase_bytes(svg)
    assert payload[:4] == b"ASEF"
    major, minor, blocks = struct.unpack(">HHI", payload[4:12])
    assert (major, minor) == (1, 0)
    assert blocks >= 3

    exported = build_export(svg, "ase")
    assert exported["encoding"] == "base64"
    assert base64.b64decode(exported["content"])[:4] == b"ASEF"


async def test_scoped_api_key_can_read_but_not_create(client):
    created = await client.post(
        "/api/v1/keys", json={"name": "read only", "scopes": ["read"]}
    )
    assert created.status_code == 201, created.text
    token = created.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/providers", headers=headers)).status_code == 200
    denied = await client.post(
        "/api/v1/providers",
        headers=headers,
        json={"name": "denied", "type": "mock", "model_id": "mock-svg-v1"},
    )
    assert denied.status_code == 401


async def test_batch_runs_and_downloads_manifest(client):
    from tests.test_api import png_bytes

    project = (await client.post("/api/v1/projects", json={"title": "batch"})).json()
    upload = await client.post(
        "/api/v1/images",
        data={"project_id": project["id"]},
        files={"file": ("batch.png", png_bytes(), "image/png")},
    )
    assert upload.status_code == 201, upload.text
    image_id = upload.json()["id"]
    provider = await client.post(
        "/api/v1/providers",
        json={"name": "Batch tracer", "type": "local-tracer", "model_id": "cubic-bezier-v1"},
    )
    assert provider.status_code == 201, provider.text
    batch = await client.post(
        "/api/v1/batches",
        json={
            "project_id": project["id"],
            "image_ids": [image_id],
            "provider_id": provider.json()["id"],
            "output_formats": ["svg", "dxf"],
            "jobs": 1,
        },
    )
    assert batch.status_code == 201, batch.text
    batch_id = batch.json()["id"]

    import asyncio

    for _ in range(60):
        current = await client.get(f"/api/v1/batches/{batch_id}")
        if current.json()["status"] in {"completed", "partial", "failed"}:
            break
        await asyncio.sleep(0.1)
    assert current.json()["status"] == "completed", current.text

    download = await client.get(f"/api/v1/batches/{batch_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        names = archive.namelist()
        assert "manifest.json" in names
        assert any(name.endswith(".svg") for name in names)
        assert any(name.endswith(".dxf") for name in names)


def test_preprocessing_auto_crop_upscale_and_background_removal(tmp_path):
    from PIL import Image, ImageDraw
    from app.engines.ingestion import ingest_image
    from app.engines.preprocessing import preprocess_image

    image = Image.new("RGB", (100, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 80, 80), fill="#cc2222")
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    ingested = ingest_image(buffer.getvalue(), "square.png")
    result = preprocess_image(
        ingested,
        "preprocess-test",
        "aspect",
        auto_crop=True,
        upscale=2,
        remove_background=True,
    )
    assert "auto-crop" in result.metadata.operations
    assert "upscale-2x" in result.metadata.operations
    assert "remove-background" in result.metadata.operations
    assert 100 < result.metadata.processed_width < 200
    assert 100 < result.metadata.processed_height < 200
    processed = Image.open(result.path)
    assert processed.mode == "RGBA"
    assert processed.getpixel((0, 0))[3] == 0
