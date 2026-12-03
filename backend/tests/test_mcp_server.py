"""MCP stdio server: protocol handshake, tool dispatch and failure modes."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from app.mcp import server as mcp


class FakeClient:
    """Stand-in for BackendClient with scripted responses."""

    def __init__(self, routes: dict[str, Any] | None = None) -> None:
        self.base_url = "http://stub"
        self.routes = routes or {}
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self.calls.append((method, path, kwargs))
        key = f"{method} {path}"
        if key not in self.routes:
            raise mcp.ToolError(f"unscripted call: {key}")
        return self.routes[key]


def _server(routes: dict[str, Any] | None = None) -> tuple[mcp.McpServer, FakeClient]:
    client = FakeClient(routes)
    return mcp.McpServer(client), client


def _result(server: mcp.McpServer, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    assert response is not None
    return response


def test_initialize_negotiates_protocol_and_advertises_tools() -> None:
    server, _ = _server()
    response = _result(
        server,
        "initialize",
        {"protocolVersion": "2025-06-18", "clientInfo": {"name": "test-ide", "version": "1"}},
    )
    assert response["result"]["protocolVersion"] == "2025-06-18"
    assert response["result"]["serverInfo"] == {"name": mcp.SERVER_NAME, "version": mcp.SERVER_VERSION}
    assert "tools" in response["result"]["capabilities"]


def test_unknown_protocol_version_falls_back() -> None:
    server, _ = _server()
    response = _result(server, "initialize", {"protocolVersion": "1999-01-01"})
    assert response["result"]["protocolVersion"] == mcp.PROTOCOL_VERSION


def test_middle_protocol_version_is_supported() -> None:
    server, _ = _server()
    response = _result(server, "initialize", {"protocolVersion": "2025-03-26"})
    assert response["result"]["protocolVersion"] == "2025-03-26"
    assert response["result"]["serverInfo"]["version"] == mcp.SERVER_VERSION


def test_capability_probes_return_empty_collections() -> None:
    server, _ = _server()
    assert _result(server, "resources/list")["result"] == {"resources": []}
    assert _result(server, "prompts/list")["result"] == {"prompts": []}
    assert _result(server, "logging/setLevel", {"level": "info"})["result"] == {}
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/cancelled"}) is None


def test_tools_list_is_complete_and_well_formed() -> None:
    server, _ = _server()
    tools = _result(server, "tools/list")["result"]["tools"]
    assert [tool["name"] for tool in tools] == [
        "list_providers",
        "discover_models",
        "vectorize_image",
        "get_generation",
        "export_svg",
        "validate_svg",
    ]
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"
        assert set(HANDLER_NAMES) == set(mcp.HANDLERS)


HANDLER_NAMES = ["list_providers", "discover_models", "vectorize_image", "get_generation", "export_svg", "validate_svg"]


def test_notifications_do_not_produce_a_response() -> None:
    server, _ = _server()
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert _result(server, "ping")["result"] == {}
    assert _result(server, "tools/list")["result"]["tools"]


def test_list_providers_tool_omits_readable_keys() -> None:
    routes = {
        "GET /api/v1/providers": [
            {
                "id": "prov_1",
                "name": "Deterministic mock",
                "type": "mock",
                "model_id": "mock-v1",
                "api_key_masked": None,
                "capabilities": {"image_input": True, "mock": True},
            }
        ]
    }
    server, client = _server(routes)
    response = _result(server, "tools/call", {"name": "list_providers", "arguments": {}})
    text = response["result"]["content"][0]["text"]
    assert response["result"]["isError"] is False
    assert "prov_1" in text
    assert "sk-" not in text
    assert client.calls[0][1] == "/api/v1/providers"


def test_discover_models_tool_reports_upstream_failure_as_content_error() -> None:
    routes = {
        "POST /api/v1/providers/discover-models": {
            "ok": False,
            "models": [],
            "message": "Model catalogue returned HTTP 401: bad key",
        }
    }
    server, _ = _server(routes)
    response = _result(
        server,
        "tools/call",
        {"name": "discover_models", "arguments": {"base_url": "https://api.example.com/v1"}},
    )
    assert response["result"]["isError"] is True
    assert "401" in response["result"]["content"][0]["text"]


def test_unknown_tool_is_a_content_error() -> None:
    server, _ = _server()
    response = _result(server, "tools/call", {"name": "does_not_exist", "arguments": {}})
    assert response["result"]["isError"] is True
    assert "Unknown tool" in response["result"]["content"][0]["text"]


def test_unknown_method_is_a_jsonrpc_error() -> None:
    server, _ = _server()
    response = _result(server, "no/such/method")
    assert response["error"]["code"] == -32000


def test_vectorize_image_runs_the_full_pipeline(tmp_path: Path) -> None:
    image = tmp_path / "logo.png"
    image.write_bytes(b"fake-image-bytes")

    routes = {
        "GET /api/v1/providers": [
            {
                "id": "prov_1",
                "name": "Mock",
                "type": "mock",
                "model_id": "mock-v1",
                "capabilities": {"image_input": True, "mock": True},
            }
        ],
        "POST /api/v1/projects": {"id": "prj_1"},
        "POST /api/v1/images": {"id": "img_1"},
        "POST /api/v1/generations": {"id": "gen_1"},
        "GET /api/v1/generations/gen_1": {
            "id": "gen_1",
            "status": "completed",
            "svg": "<svg xmlns='http://www.w3.org/2000/svg'><rect width='10' height='10'/></svg>",
            "certificate": {"colors": {"opaque": 1, "translucent": 0}, "geometry": {"elements": 1}},
            "error": None,
        },
    }
    server, client = _server(routes)
    response = _result(
        server,
        "tools/call",
        {"name": "vectorize_image", "arguments": {"image_path": str(image), "color_count": 4}},
    )
    assert response["result"]["isError"] is False
    text = response["result"]["content"][0]["text"]
    assert "gen_1" in text and "<svg" in text and "1 opaque" in text

    paths = [call[1] for call in client.calls]
    assert paths[:4] == [
        "/api/v1/providers",
        "/api/v1/projects",
        "/api/v1/images",
        "/api/v1/generations",
    ]
    generation_body = client.calls[3][2]["json"]
    assert generation_body["settings"]["color_mode"] == "exact"
    assert generation_body["settings"]["color_count"] == 4


def test_export_svg_writes_the_file(tmp_path: Path) -> None:
    target = tmp_path / "out" / "art.svg"
    routes = {
        "GET /api/v1/generations/gen_1": {"id": "gen_1", "status": "completed", "svg": "<svg/>"},
        "POST /api/v1/export": {"content": "<svg>exported</svg>", "mime": "image/svg+xml", "filename": "art.svg"},
    }
    server, client = _server(routes)
    response = _result(
        server,
        "tools/call",
        {"name": "export_svg", "arguments": {"generation_id": "gen_1", "output_path": str(target)}},
    )
    assert response["result"]["isError"] is False
    assert target.read_text(encoding="utf-8") == "<svg>exported</svg>"
    assert client.calls[1][2]["json"]["generation_id"] == "gen_1"


def test_serve_handles_a_line_delimited_session() -> None:
    server, _ = _server({"GET /api/v1/providers": []})
    stdin = io.StringIO(
        "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                "not-json",
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_providers"}}),
            ]
        )
        + "\n"
    )
    stdout = io.StringIO()
    server.serve(stdin, stdout)
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [line["id"] for line in lines] == [1, 2, None, 3]
    assert lines[2]["error"]["code"] == -32700
    assert lines[3]["result"]["isError"] is False
