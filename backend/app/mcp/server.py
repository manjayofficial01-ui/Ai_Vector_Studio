"""MCP (Model Context Protocol) server for Ai_Vector_Studio.

Any MCP-capable IDE — Claude Desktop, Cursor, VS Code, Windsurf, CodeBuddy —
can drive the app through this stdio server: list providers, discover a model
catalogue, vectorise an image and export the result without opening the GUI.

The transport is newline-delimited JSON-RPC 2.0 over stdin/stdout, which is the
MCP stdio convention. Nothing is written to stdout except protocol messages;
diagnostics go to stderr.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, TextIO

import httpx

SERVER_NAME = "ai-vector-studio"
SERVER_VERSION = "0.3.3"
PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")

DEFAULT_URL = "http://127.0.0.1:8000"
TERMINAL_STATUSES = {"completed", "failed", "cancelled"}
def _backend_dir() -> Path:
    """Locate the backend source tree, accounting for a PyInstaller bundle."""
    override = os.getenv("VECTOR_STUDIO_BACKEND")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        # .../resources/backend/runtime/<mcp exe> -> .../resources/backend
        return Path(sys.executable).resolve().parent.parent
    return Path(__file__).resolve().parents[2]


class ToolError(RuntimeError):
    """Raised when a tool cannot complete; surfaced as isError content."""


def _log(message: str) -> None:
    print(f"[ai-vector-studio-mcp] {message}", file=sys.stderr, flush=True)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class BackendClient:
    """Thin HTTP client for the local Ai_Vector_Studio API."""

    def __init__(self, base_url: str | None = None, autostart: bool = True) -> None:
        self.base_url = (base_url or os.getenv("VECTOR_STUDIO_URL") or DEFAULT_URL).rstrip("/")
        self.autostart = autostart
        self._process: subprocess.Popen[bytes] | None = None
        self._client = httpx.Client(base_url=self.base_url, timeout=120.0)

    # -- lifecycle ---------------------------------------------------------
    def ensure_running(self) -> None:
        if self._healthy():
            return
        if not self.autostart:
            raise ToolError(
                f"Ai_Vector_Studio is not reachable at {self.base_url}. Start the app, "
                "or set VECTOR_STUDIO_URL to a running instance."
            )
        self._spawn()

    def _healthy(self) -> bool:
        try:
            response = self._client.get("/health", timeout=2.0)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def _spawn(self) -> None:
        port = _free_port()
        url = f"http://127.0.0.1:{port}"
        root = _backend_dir()
        env = {
            **os.environ,
            "PYTHONUNBUFFERED": "1",
            "DATA_DIR": os.getenv("DATA_DIR", str(root / "data")),
        }
        if getattr(sys, "frozen", False):
            bundled = Path(sys.executable).with_name("ai-vector-studio-backend.exe")
            if not bundled.is_file():
                raise ToolError(
                    f"Bundled backend not found next to {sys.executable}. "
                    "Start Ai_Vector_Studio first, or set VECTOR_STUDIO_URL."
                )
            command = [str(bundled), "--host", "127.0.0.1", "--port", str(port)]
        else:
            command = [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]
        _log(f"starting backend on {url}")
        self._process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            command,
            cwd=str(root),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.base_url = url
        self._client.close()
        self._client = httpx.Client(base_url=url, timeout=120.0)

        deadline = time.time() + 60
        while time.time() < deadline:
            if self._healthy():
                _log("backend ready")
                return
            if self._process.poll() is not None:
                raise ToolError("The backend exited during startup. Run the app once to check its logs.")
            time.sleep(0.5)
        raise ToolError("The backend did not become ready within 60 seconds.")

    def close(self) -> None:
        self._client.close()
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None

    # -- requests ----------------------------------------------------------
    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self.ensure_running()
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ToolError(f"Cannot reach the app at {self.base_url}: {exc.__class__.__name__}") from exc
        if response.status_code >= 400:
            detail = response.text.strip()[:400]
            try:
                payload = response.json()
                detail = payload.get("error", {}).get("message") or detail
            except ValueError:
                pass
            raise ToolError(f"{method} {path} failed ({response.status_code}): {detail}")
        if response.status_code == 204 or not response.content:
            return None
        return response.json()


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _pick_provider(client: BackendClient, provider_id: str | None) -> dict[str, Any]:
    providers = client.request("GET", "/api/v1/providers") or []
    if provider_id:
        for provider in providers:
            if provider["id"] == provider_id:
                return provider
        raise ToolError(f"No provider with id {provider_id}. Call list_providers first.")

    usable = [p for p in providers if p.get("capabilities", {}).get("image_input")]
    if not usable:
        raise ToolError(
            "No provider accepts image input. Add one in the app's Settings, then retry."
        )
    # Prefer a real model over the deterministic mock when both exist.
    usable.sort(key=lambda p: bool(p.get("capabilities", {}).get("mock")))
    return usable[0]


def tool_list_providers(client: BackendClient, args: dict[str, Any]) -> str:
    providers = client.request("GET", "/api/v1/providers") or []
    if not providers:
        return "No providers are configured. Add one in the app's Settings."
    lines = []
    for provider in providers:
        caps = provider.get("capabilities", {})
        lines.append(
            f"- {provider['name']} | id={provider['id']} | type={provider['type']} "
            f"| model={provider['model_id']} | image_input={bool(caps.get('image_input'))} "
            f"| mock={bool(caps.get('mock'))} | key={provider.get('api_key_masked') or 'none'}"
        )
    return "\n".join(lines)


def tool_discover_models(client: BackendClient, args: dict[str, Any]) -> str:
    body: dict[str, Any] = {
        "type": args.get("provider_type") or "openai-compatible",
        "base_url": args.get("base_url"),
    }
    if args.get("api_key"):
        body["api_key"] = args["api_key"]
    if args.get("provider_id"):
        body["provider_id"] = args["provider_id"]
    result = client.request("POST", "/api/v1/providers/discover-models", json=body)
    if not result.get("ok"):
        raise ToolError(result.get("message") or "Discovery failed.")
    models = result.get("models", [])
    listing = "\n".join(
        f"- {model['id']}" + (f" ({model['modality']})" if model.get("modality") else "")
        for model in models
    )
    return f"{len(models)} models available:\n{listing}"


def tool_vectorize_image(client: BackendClient, args: dict[str, Any]) -> str:
    image_path = Path(str(args.get("image_path") or "")).expanduser()
    if not image_path.is_file():
        raise ToolError(f"Image not found: {image_path}")

    provider = _pick_provider(client, args.get("provider_id"))
    timeout = float(args.get("timeout_seconds") or 300)

    project = client.request(
        "POST", "/api/v1/projects", json={"title": args.get("project_title") or image_path.stem}
    )
    with image_path.open("rb") as handle:
        image = client.request(
            "POST",
            "/api/v1/images",
            data={"project_id": project["id"]},
            files={"file": (image_path.name, handle.read(), "application/octet-stream")},
        )

    settings: dict[str, Any] = {"mode": args.get("mode") or "auto"}
    if args.get("color_mode"):
        settings["color_mode"] = args["color_mode"]
        if args["color_mode"] != "unlimited":
            settings["color_count"] = int(args.get("color_count") or 8)
    elif args.get("color_count"):
        settings["color_mode"] = "exact"
        settings["color_count"] = int(args["color_count"])
    if args.get("optimize_preset"):
        settings["optimize_preset"] = args["optimize_preset"]
    if args.get("accessible") is not None:
        settings["accessible"] = bool(args["accessible"])
    # Vectorization controls (2026 competitive parity).
    if args.get("shape_density") is not None:
        settings["shape_density"] = int(args["shape_density"])
    if args.get("color_variety") is not None:
        settings["color_variety"] = int(args["color_variety"])
    if args.get("curve_policy"):
        settings["curve_policy"] = args["curve_policy"]
    if args.get("line_fit_tolerance") is not None:
        settings["line_fit_tolerance"] = float(args["line_fit_tolerance"])
    if args.get("seam_fill") is not None:
        settings["seam_fill"] = bool(args["seam_fill"])
    if args.get("shape_stacking"):
        settings["shape_stacking"] = args["shape_stacking"]
    if args.get("group_by"):
        settings["group_by"] = args["group_by"]
    if args.get("output_mode"):
        settings["output_mode"] = args["output_mode"]
        if args.get("monochrome_threshold") is not None:
            settings["monochrome_threshold"] = float(args["monochrome_threshold"])
    if args.get("snap_to_axis") is not None:
        settings["snap_to_axis"] = bool(args["snap_to_axis"])
    if args.get("target_palette"):
        settings["target_palette"] = [str(entry) for entry in args["target_palette"]]
        settings["palette_tolerance"] = float(args.get("palette_tolerance") or 1.0)

    generation = client.request(
        "POST",
        "/api/v1/generations",
        json={
            "project_id": project["id"],
            "image_id": image["id"],
            "provider_id": provider["id"],
            "settings": settings,
        },
    )

    generation_id = generation["id"]
    deadline = time.time() + timeout
    record = generation
    while time.time() < deadline:
        record = client.request("GET", f"/api/v1/generations/{generation_id}")
        if record.get("status") in TERMINAL_STATUSES:
            break
        time.sleep(1.0)

    status = record.get("status")
    if status != "completed":
        raise ToolError(
            f"Generation {generation_id} ended as '{status}': {record.get('error') or 'no error detail'}"
        )

    certificate = record.get("certificate") or {}
    colours = certificate.get("colors", {})
    summary = [
        f"Vectorised {image_path.name} with {provider['name']} ({provider['model_id']}).",
        f"generation_id: {generation_id}",
        f"svg_bytes: {len(record.get('svg') or '')}",
        f"colours: {colours.get('opaque', 'n/a')} opaque / {colours.get('translucent', 0)} translucent",
        f"elements: {(certificate.get('geometry') or {}).get('elements', 'n/a')}",
        "",
        "```svg",
        (record.get("svg") or "")[:12000],
        "```",
    ]
    return "\n".join(summary)


def tool_get_generation(client: BackendClient, args: dict[str, Any]) -> str:
    record = client.request("GET", f"/api/v1/generations/{args['generation_id']}")
    body = [
        f"status: {record.get('status')}",
        f"generation_id: {record.get('id')}",
        f"svg_bytes: {len(record.get('svg') or '')}",
    ]
    if record.get("error"):
        body.append(f"error: {record['error']}")
    if record.get("svg"):
        body.extend(["", "```svg", record["svg"][:12000], "```"])
    return "\n".join(body)


def tool_export_svg(client: BackendClient, args: dict[str, Any]) -> str:
    generation = client.request("GET", f"/api/v1/generations/{args['generation_id']}")
    svg = generation.get("svg")
    if not svg:
        raise ToolError("That generation has no SVG yet.")

    result = client.request(
        "POST",
        "/api/v1/export",
        json={
            "svg": svg,
            "format": args.get("format") or "svg",
            "generation_id": generation["id"],
        },
    )
    content = result.get("content") or ""

    target = args.get("output_path")
    if target:
        path = Path(str(target)).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} bytes to {path} ({result.get('mime')})."

    return f"{result.get('filename')} ({result.get('mime')}, {len(content)} bytes)\n\n{content[:12000]}"


def tool_validate_svg(client: BackendClient, args: dict[str, Any]) -> str:
    result = client.request("POST", "/api/v1/svg/validate", json={"svg": args["svg"]})
    return json.dumps(result, indent=2)[:4000]


TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_providers",
        "description": "List the model providers configured in Ai_Vector_Studio, with masked keys and capabilities.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "discover_models",
        "description": "List the models a provider base URL advertises (GET /models). Use this before setting a model id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_url": {"type": "string", "description": "Provider base URL, e.g. https://api.example.com/v1"},
                "api_key": {"type": "string", "description": "Optional API key; omit when using provider_id"},
                "provider_id": {"type": "string", "description": "Reuse the key already stored for this provider"},
                "provider_type": {
                    "type": "string",
                    "enum": ["openai-compatible", "native-svg", "custom-rest"],
                    "default": "openai-compatible",
                },
            },
            "required": ["base_url"],
        },
    },
    {
        "name": "vectorize_image",
        "description": (
            "Vectorise a raster image into editable SVG: creates a project, uploads the image, "
            "runs the generation and waits for it to finish. Returns the SVG and a certificate summary."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "image_path": {"type": "string", "description": "Absolute path to a PNG/JPEG/WebP/BMP/TIFF file"},
                "provider_id": {"type": "string", "description": "Optional provider id; defaults to the first image-capable provider"},
                "project_title": {"type": "string"},
                "mode": {
                    "type": "string",
                    "enum": ["auto", "precision", "illustration", "photo", "custom"],
                    "default": "auto",
                },
                "color_count": {"type": "integer", "minimum": 2, "maximum": 256, "description": "Target palette size"},
                "color_mode": {"type": "string", "enum": ["unlimited", "max", "exact"]},
                "optimize_preset": {"type": "string", "enum": ["none", "preserve", "balanced", "minimize"]},
                "accessible": {"type": "boolean", "description": "Add role/title/desc semantics to the SVG"},
                "shape_density": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 16,
                    "description": "Relative shape detail scale; 8 is neutral",
                },
                "color_variety": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 8,
                    "description": "Relative colour range scale; 4 is neutral",
                },
                "curve_policy": {"type": "string", "enum": ["auto", "polygon", "smooth"]},
                "line_fit_tolerance": {
                    "type": "number",
                    "minimum": 0.001,
                    "maximum": 1.0,
                    "description": "Straight-line substitution tolerance in px; lower traces closer",
                },
                "seam_fill": {"type": "boolean", "description": "Close hairline gaps between adjacent regions"},
                "shape_stacking": {"type": "string", "enum": ["auto", "stacked", "cutouts"]},
                "group_by": {"type": "string", "enum": ["none", "color", "semantic"]},
                "output_mode": {"type": "string", "enum": ["color", "grayscale", "monochrome"]},
                "monochrome_threshold": {"type": "number", "minimum": 0, "maximum": 1},
                "snap_to_axis": {"type": "boolean", "description": "Snap near-axis edges to exact horizontals/verticals"},
                "target_palette": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "description": "Brand colours as #rrggbb; paints snap to them within tolerance",
                },
                "palette_tolerance": {"type": "number", "minimum": 0, "maximum": 2, "default": 1.0},
                "timeout_seconds": {"type": "number", "default": 300},
            },
            "required": ["image_path"],
        },
    },
    {
        "name": "get_generation",
        "description": "Fetch the status and SVG of an existing generation by id.",
        "inputSchema": {
            "type": "object",
            "properties": {"generation_id": {"type": "string"}},
            "required": ["generation_id"],
        },
    },
    {
        "name": "export_svg",
        "description": (
            "Export a finished generation through the server-side export pipeline, which attaches "
            "provenance and a fresh certificate. Optionally writes the file to disk."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "generation_id": {"type": "string"},
                "format": {
                    "type": "string",
                    "enum": ["svg", "svg-browser", "svg-compact", "svg-editor"],
                    "default": "svg",
                },
                "output_path": {"type": "string", "description": "Optional path to write the exported file"},
            },
            "required": ["generation_id"],
        },
    },
    {
        "name": "validate_svg",
        "description": "Validate an SVG document against the app's security and structure rules.",
        "inputSchema": {
            "type": "object",
            "properties": {"svg": {"type": "string"}},
            "required": ["svg"],
        },
    },
]

HANDLERS: dict[str, Callable[[BackendClient, dict[str, Any]], str]] = {
    "list_providers": tool_list_providers,
    "discover_models": tool_discover_models,
    "vectorize_image": tool_vectorize_image,
    "get_generation": tool_get_generation,
    "export_svg": tool_export_svg,
    "validate_svg": tool_validate_svg,
}


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------

class McpServer:
    """Minimal JSON-RPC 2.0 / MCP server over a line-delimited stdio stream."""

    def __init__(self, client: BackendClient) -> None:
        self.client = client

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        request_id = message.get("id")
        is_notification = "id" not in message

        try:
            result = self._dispatch(str(method), message.get("params") or {})
        except ToolError as exc:
            if is_notification:
                return None
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32000, "message": str(exc)}}
        except Exception as exc:  # noqa: BLE001 - never crash the transport
            _log(f"internal error handling {method}: {exc!r}")
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32603, "message": f"Internal error: {exc.__class__.__name__}"},
            }

        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == "initialize":
            requested = params.get("protocolVersion")
            version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
            return {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": (
                    "Drive Ai_Vector_Studio: list_providers to see available models, "
                    "vectorize_image to convert a raster image, then export_svg to save the SVG."
                ),
            }
        if method in {"notifications/initialized", "initialized", "notifications/cancelled"}:
            return {}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        # Some clients probe these even when the server does not advertise them.
        # Answering with empty collections avoids noisy "unknown method" errors.
        if method in {"resources/list", "resources/templates/list"}:
            return {"resources": []}
        if method == "prompts/list":
            return {"prompts": []}
        if method == "logging/setLevel":
            return {}
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            handler = HANDLERS.get(str(name))
            if handler is None:
                return {
                    "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
                    "isError": True,
                }
            try:
                text = handler(self.client, arguments)
            except ToolError as exc:
                # Tool-level failures are MCP content errors, not transport errors.
                return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            except Exception as exc:  # noqa: BLE001 - never crash the transport
                return {
                    "content": [{"type": "text", "text": f"{exc.__class__.__name__}: {exc}"}],
                    "isError": True,
                }
            return {"content": [{"type": "text", "text": text}], "isError": False}
        raise ToolError(f"Unknown method: {method}")

    def serve(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        source = stdin or sys.stdin
        sink = stdout or sys.stdout
        _log(f"listening on stdio, backend {self.client.base_url}")
        for line in source:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                self._write(sink, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                continue
            if not isinstance(message, dict):
                self._write(sink, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}})
                continue
            response = self.handle(message)
            if response is not None:
                self._write(sink, response)

    @staticmethod
    def _write(sink: TextIO, payload: dict[str, Any]) -> None:
        sink.write(json.dumps(payload) + "\n")
        sink.flush()


def main() -> int:
    autostart = os.getenv("VECTOR_STUDIO_AUTOSTART", "1").lower() not in {"0", "false", "no"}
    client = BackendClient(autostart=autostart)
    server = McpServer(client)
    try:
        server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
