"""Local AI model manager: runtime scan, loopback guard and discovery."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.config import settings
from app.engines.providers.local_manager import _parse_ports, scan_local_runtimes


def test_parse_ports_rejects_out_of_range_and_garbage() -> None:
    assert _parse_ports("8123, not-a-port, 70000, 0, 65535") == [8123, 65535]
    assert _parse_ports(None) == []
    assert _parse_ports("") == []


def test_scan_targets_loopback_only() -> None:
    """The scan host is hard-coded so user input can never redirect it."""
    from app.engines.providers.local_manager import SCAN_HOST

    assert SCAN_HOST == "127.0.0.1"


def test_scan_reports_no_runtime_when_ports_are_closed() -> None:
    result = asyncio.run(scan_local_runtimes())
    assert result.ok is False
    assert result.runtimes == []
    assert result.scanned  # well-known ports were probed
    assert "No local AI runtime" in (result.message or "")


def test_scan_detects_mock_runtime() -> None:
    """A loopback server exposing /v1/models is reported with its catalogue."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    catalogue = {"data": [{"id": "qwen2.5-7b"}, {"id": "starvector-1b"}]}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/v1/models":
                body = json.dumps(catalogue).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = asyncio.run(scan_local_runtimes(extra_ports=str(port)))
    finally:
        server.shutdown()
        server.server_close()

    assert result.ok is True
    assert len(result.runtimes) == 1
    runtime = result.runtimes[0]
    assert runtime.base_url == f"http://127.0.0.1:{port}"
    assert [m.id for m in runtime.models] == ["qwen2.5-7b", "starvector-1b"]


async def test_scan_endpoint_is_read_scoped(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/providers/local-runtimes")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is False  # nothing listening in CI
    assert isinstance(payload["scanned"], list)


async def test_discovery_allows_loopback_for_local_model_type(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """local-model discovery works even when ALLOW_LOCAL_PROVIDERS is off."""
    monkeypatch.setattr(settings, "allow_local_providers", False)
    response = await client.post(
        "/api/v1/providers/discover-models",
        json={"type": "local-model", "base_url": "http://127.0.0.1:1/v1"},
    )
    assert response.status_code == 200
    payload = response.json()
    # Connection refused is a graceful failure, not an SSRF rejection.
    assert payload["ok"] is False
    assert "Connection failed" in (payload["message"] or "")

    # The same loopback URL as openai-compatible is still guarded.
    response = await client.post(
        "/api/v1/providers/discover-models",
        json={"type": "openai-compatible", "base_url": "http://127.0.0.1:1/v1"},
    )
    assert response.status_code == 422


async def test_local_model_provider_rejects_remote_hosts(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/providers/test",
        json={
            "type": "local-model",
            "base_url": "https://api.example.com/v1",
            "model_id": "x",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is False
    assert "loopback" in (payload["message"] or "")


async def test_local_model_provider_create_requires_no_key(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/providers",
        json={
            "name": "Ollama local",
            "type": "local-model",
            "base_url": "http://127.0.0.1:11434/v1",
            "model_id": "qwen2.5-7b",
        },
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["type"] == "local-model"
    assert payload["capabilities"]["continuation"] is True
