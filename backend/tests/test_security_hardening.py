"""Regressions for the 5 Dec 2026 external review (S1-S16)."""

from __future__ import annotations

import base64
import gzip
import io
from urllib.parse import quote

import pytest
from PIL import Image

from app.config import settings
from app.engines.exporting import build_export
from app.engines.ingestion import ingest_image
from app.engines.svg_security import sanitize_svg


DEEP_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
    + "".join(
        f'<g id="n{i}"><use href="#n{i + 1}"/></g>' for i in range(1_100)
    )
    + '<g id="n1100"><rect width="1" height="1"/></g></svg>'
)


def test_deep_reference_chain_does_not_raise():
    result = sanitize_svg(DEEP_SVG)
    assert not result.errors
    assert any(issue.code == "reference-depth" for issue in result.warnings)


def test_reference_cycle_is_reported():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<g id="a"><use href="#b"/></g><g id="b"><use href="#a"/></g></svg>'
    )
    result = sanitize_svg(svg)
    assert any(issue.code == "reference-cycle" for issue in result.warnings)


def test_cumulative_path_command_limit_is_a_document_error(monkeypatch):
    monkeypatch.setattr(settings, "max_path_commands", 10)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<path d="M0 0L1 1L2 2L3 3L4 4L5 5"/>'
        '<path d="M6 6L7 7L8 8L9 9L10 10L11 11"/></svg>'
    )
    result = sanitize_svg(svg)
    assert result.svg is None
    assert result.errors[0].code == "resource-limit"


def test_three_duplicate_ids_keep_distinct_references():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<g id="x"/><g id="x"/><g id="x"/>'
        '<use href="#x"/></svg>'
    )
    result = sanitize_svg(svg)
    assert result.svg is not None
    assert 'id="x"' in result.svg and 'id="x-2"' in result.svg and 'id="x-3"' in result.svg
    assert "#x-3-2" not in result.svg


def test_svg_compact_preserves_text_whitespace():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<text xml:space="preserve">a    b</text></svg>'
    )
    assert "a    b" in build_export(svg, "svg-compact")["content"]


def test_ingestion_checks_pixels_before_decode(monkeypatch):
    monkeypatch.setattr(settings, "max_pixels", 100)
    called = []

    def forbidden(image):
        called.append(True)
        return image

    monkeypatch.setattr("app.engines.ingestion.ImageOps.exif_transpose", forbidden)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 32), "blue").save(buffer, format="PNG")
    with pytest.raises(Exception) as exc:
        ingest_image(buffer.getvalue(), "sample.png")
    assert "pixel limit" in str(exc.value)
    assert not called


async def test_api_token_is_required_when_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "api_token", "test-secret-token")
    assert (await client.get("/api/v1/providers")).status_code == 401
    response = await client.get(
        "/api/v1/providers", headers={"Authorization": "Bearer test-secret-token"}
    )
    assert response.status_code == 200


async def test_sse_query_token_is_accepted(client, monkeypatch):
    monkeypatch.setattr(settings, "api_token", "test-secret-token")
    response = await client.get(
        "/api/v1/generations/unknown/events?token=test-secret-token"
    )
    assert response.status_code == 404  # authenticated, so the route's 404 is reached


async def test_sse_query_token_is_url_decoded(client, monkeypatch):
    token = "team+token/with=chars"
    monkeypatch.setattr(settings, "api_token", token)
    encoded = quote(token, safe="")
    response = await client.get(
        f"/api/v1/generations/unknown/events?token={encoded}"
    )
    assert response.status_code == 404  # authenticated, so the route's 404 is reached


@pytest.mark.parametrize(
    ("format_", "magic"),
    [
        ("svgz", b"\x1f\x8b"),
        ("pdf", b"%PDF-"),
        ("eps", b"%!PS-Adobe"),
        ("dxf", b"SECTION"),
    ],
)
def test_production_exports_are_real_vector_bytes(format_, magic):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        'viewBox="0 0 100 100"><path d="M10 10L90 10L90 90Z" fill="#00aa88"/></svg>'
    )
    result = build_export(svg, format_)
    assert result["encoding"] == "base64"
    payload = base64.b64decode(result["content"])
    assert magic in payload[:256]
    if format_ == "svgz":
        assert b"<svg" in gzip.decompress(payload)


async def test_revisions_routes_list_and_restore(client, monkeypatch):
    from app.db import repository as repo

    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'
    async def fake_list_revisions(_id):
        return [_fake_revision()]

    monkeypatch.setattr(repo, "get_generation", _fake_generation)
    monkeypatch.setattr(repo, "list_revisions", fake_list_revisions)
    async def fake_get_revision(_id, rid):
        return _fake_revision(rid)

    async def fake_add_revision(_id, label, _svg):
        return _fake_revision("rev-2", label)

    monkeypatch.setattr(repo, "get_revision", fake_get_revision)
    monkeypatch.setattr(repo, "add_revision", fake_add_revision)
    updated = []

    async def fake_update(_id, changes):
        updated.append(changes)
        return {}

    monkeypatch.setattr(repo, "update_generation", fake_update)

    listed = await client.get("/api/v1/generations/gen-1/revisions")
    assert listed.status_code == 200 and listed.json()[0]["label"] == "generated"

    saved = await client.patch(
        "/api/v1/generations/gen-1/svg", json={"svg": svg, "label": "manual-edit"}
    )
    assert saved.status_code == 200

    restored = await client.post(
        "/api/v1/generations/gen-1/revisions/rev-1/restore"
    )
    assert restored.status_code == 200
    assert updated[-1]["svg"] == _fake_revision()["svg"]


async def _fake_generation(generation_id: str):
    return {"id": generation_id, "project_id": "prj-1", "status": "completed"}


def _fake_revision(revision_id: str = "rev-1", label: str = "generated"):
    return {
        "id": revision_id,
        "generation_id": "gen-1",
        "label": label,
        "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>',
        "created_at": "2026-12-05T00:00:00Z",
    }
