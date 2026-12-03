"""Model discovery: URL guard, catalogue parsing and credential hygiene."""

from __future__ import annotations

from typing import Any

import pytest

from app.engines.providers import discovery as discovery_module
from app.engines.providers.discovery import _as_option, _catalogue_entries, _scrub, discover_models

SECRET = "sk-live-9f3ac2b7e14d"
BASE = "https://api.example.com/v1"


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve every host to a public address so the SSRF guard runs offline."""
    from app.engines.providers import base as base_module

    monkeypatch.setattr(
        base_module.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )


class _Response:
    def __init__(self, status_code: int = 200, payload: Any = None, text: str | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else str(payload)

    def json(self) -> Any:
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class _Client:
    def __init__(self, response: _Response, *, raise_error: bool = False) -> None:
        self._response = response
        self._raise = raise_error
        self.calls: list[dict[str, Any]] = []

    async def __aenter__(self) -> "_Client":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get(self, url: str, headers: dict[str, str] | None = None) -> _Response:
        self.calls.append({"url": url, "headers": headers or {}})
        if self._raise:
            import httpx

            raise httpx.ConnectError("boom")
        return self._response


def _patch(monkeypatch: pytest.MonkeyPatch, response: _Response, *, raise_error: bool = False) -> _Client:
    client = _Client(response, raise_error=raise_error)
    monkeypatch.setattr(
        discovery_module.httpx, "AsyncClient", lambda **_: client
    )
    return client


def test_parses_openai_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "object": "list",
        "data": [
            {"id": "qwen/qwen3.8-max", "owned_by": "alibaba", "modality": "chat"},
            {"id": "gpt-4o-mini", "owned_by": "openai"},
            {"id": "qwen/qwen3.8-max", "owned_by": "duplicate"},
            "legacy-model",
        ],
    }
    client = _patch(monkeypatch, _Response(200, payload))

    import asyncio

    result = asyncio.run(discover_models({"type": "openai-compatible", "base_url": BASE, "api_key": SECRET}))

    assert result.ok is True
    assert [option.id for option in result.models] == ["gpt-4o-mini", "legacy-model", "qwen/qwen3.8-max"]
    assert result.models[2].owned_by == "alibaba"
    assert result.models[2].modality == "chat"
    assert client.calls[0]["url"] == f"{BASE}/models"
    assert client.calls[0]["headers"]["Authorization"] == f"Bearer {SECRET}"


def test_bare_list_and_wrapper_shapes() -> None:
    assert len(_catalogue_entries([{"id": "a"}])) == 1
    assert len(_catalogue_entries({"models": [{"id": "a"}]})) == 1
    assert len(_catalogue_entries({"unexpected": []})) == 0
    assert _catalogue_entries("nope") == []


def test_option_accepts_strings_and_alternate_keys() -> None:
    assert _as_option("  model-a  ").id == "model-a"
    assert _as_option({"model": "model-b"}).id == "model-b"
    assert _as_option({"name": "model-c"}).id == "model-c"
    assert _as_option({"id": "   "}) is None
    assert _as_option(42) is None
    assert _as_option({"id": "x", "display_name": "x"}).display_name is None


def test_upstream_error_is_reported_without_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    body = '{"error": {"message": "Incorrect API key provided: sk-live-9f3ac2b7e14d"}}'
    _patch(monkeypatch, _Response(401, None, text=body))

    import asyncio

    result = asyncio.run(discover_models({"type": "openai-compatible", "base_url": BASE, "api_key": SECRET}))

    assert result.ok is False
    assert "401" in (result.message or "")
    assert SECRET not in (result.message or "")
    assert "***" in (result.message or "")


def test_connection_failure_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, _Response(200, {}), raise_error=True)

    import asyncio

    result = asyncio.run(discover_models({"type": "openai-compatible", "base_url": BASE, "api_key": SECRET}))

    assert result.ok is False
    assert "Connection failed" in (result.message or "")


def test_empty_catalogue_is_not_a_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, _Response(200, {"data": []}))

    import asyncio

    result = asyncio.run(discover_models({"type": "openai-compatible", "base_url": BASE}))

    assert result.ok is False
    assert "no models" in (result.message or "").lower()


def test_plain_http_remote_url_is_rejected() -> None:
    import asyncio

    from app.core.errors import ValidationError

    with pytest.raises(ValidationError):
        asyncio.run(discover_models({"type": "openai-compatible", "base_url": "http://api.example.com/v1"}))


def test_scrub_removes_only_the_secret() -> None:
    assert _scrub(f"key {SECRET} rejected", SECRET) == "key *** rejected"
    assert _scrub("no secret here", None) == "no secret here"


async def test_endpoint_returns_models(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, _Response(200, {"data": [{"id": "model-a"}, {"id": "model-b"}]}))

    response = await client.post(
        "/api/v1/providers/discover-models",
        json={"type": "openai-compatible", "base_url": BASE, "api_key": SECRET},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert [model["id"] for model in body["models"]] == ["model-a", "model-b"]
    assert SECRET not in response.text


async def test_test_endpoint_reuses_saved_key(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A blank key field means 'use the server-side key', not 'test anonymously'."""
    from app.api import v1 as v1_module
    from app.models.schemas import ProviderTestResult

    provider = await client.post(
        "/api/v1/providers",
        json={
            "name": "Saved credential",
            "type": "openai-compatible",
            "base_url": BASE,
            "model_id": "model-a",
            "api_key": SECRET,
        },
    )
    assert provider.status_code == 201, provider.text

    captured: dict[str, Any] = {}

    class _Provider:
        async def test_connection(self) -> ProviderTestResult:
            return ProviderTestResult(ok=True, message="connected")

    def _create(config: dict[str, Any]) -> _Provider:
        captured.update(config)
        return _Provider()

    monkeypatch.setattr(v1_module, "create_provider", _create)

    response = await client.post(
        "/api/v1/providers/test",
        json={
            "type": "openai-compatible",
            "base_url": BASE,
            "model_id": "model-a",
            "provider_id": provider.json()["id"],
        },
    )

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert captured["api_key"] == SECRET
    assert SECRET not in response.text


async def test_endpoint_rejects_loopback_base_url(client: Any) -> None:
    response = await client.post(
        "/api/v1/providers/discover-models",
        json={"type": "openai-compatible", "base_url": "http://127.0.0.1:9000/v1"},
    )

    assert response.status_code == 422
    assert "ALLOW_LOCAL_PROVIDERS" in response.text
