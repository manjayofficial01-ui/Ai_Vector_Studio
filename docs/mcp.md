# Run Ai_Vector_Studio from any IDE (MCP)

Ai_Vector_Studio ships an [MCP](https://modelcontextprotocol.io) server. Any MCP-capable editor — Claude Desktop, Cursor, VS Code with an MCP extension, Windsurf, CodeBuddy, Cline — can vectorise images, inspect providers and export SVG without you opening the desktop app.

The server uses the **stdio** transport: newline-delimited JSON-RPC over stdin/stdout, no HTTP port and no API key of its own. It talks to the same local FastAPI backend the GUI uses, so projects, providers, generations and exports are shared.

## Tools

| Tool | What it does |
|---|---|
| `list_providers` | Lists configured providers with masked keys and capabilities. |
| `discover_models` | Lists the models a base URL advertises (same endpoint as the Settings autocomplete). |
| `vectorize_image` | Creates a project, uploads a raster image, runs a generation and waits for the result. Returns the SVG plus a certificate summary. |
| `get_generation` | Reads the status and SVG of an existing generation. |
| `export_svg` | Exports through the server-side pipeline (provenance + fresh certificate), optionally to a file path. |
| `validate_svg` | Checks an SVG against the app's security and structure rules. |

## Option A — from a source checkout (recommended for development)

Install the backend once:

```bash
cd Ai_Vector_Studio/backend
python -m venv .venv
.venv/Scripts/python -m pip install -e .      # Windows
# .venv/bin/python -m pip install -e .        # macOS / Linux
```

Then point your IDE at the Python interpreter in that environment:

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "C:/path/to/Ai_Vector_Studio/backend/.venv/Scripts/python.exe",
      "args": ["C:/path/to/Ai_Vector_Studio/backend/mcp_server.py"]
    }
  }
}
```

If the package is installed, the equivalent one-line command is:

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "ai-vector-studio-mcp"
    }
  }
}
```

Use absolute paths — IDEs usually launch MCP servers with their own working directory.

## Option B — from the Windows installer (no Python needed)

The installer ships a standalone MCP executable next to the backend:

```
%LOCALAPPDATA%\Programs\Ai_Vector_Studio\resources\backend\runtime\ai-vector-studio-mcp.exe
```

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Ai_Vector_Studio\\resources\\backend\\runtime\\ai-vector-studio-mcp.exe"
    }
  }
}
```

This is the default per-user location (NSIS `perMachine=false`). Expand `%LOCALAPPDATA%` to an absolute path in the config — most IDEs do not expand environment variables in `command`. The exact path depends on the installation directory you chose. In Cursor/Claude Desktop the config is JSON; in VS Code-style settings the same object usually goes under `mcp.servers` or an `mcp.json` file — check your editor's MCP documentation for the container key.

## Where to put the config

| IDE | Config location |
|---|---|
| Claude Desktop | `claude_desktop_config.json` |
| Cursor | `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global) |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| VS Code + MCP extension | `.vscode/mcp.json` or user settings |
| WorkBuddy | `~/.workbuddy-ai/mcp.json` under `mcpServers` |
| ZCode | `~/.zcode/cli/config.json` or `<project>/.zcode/config.json` under `mcp.servers`; also `~/.agents/mcp.json` under `mcpServers` |
| Qoder | `~/.mcp.json` under `mcpServers` |
| Google Antigravity | `~/.gemini/antigravity/mcp_config.json` or `<project>/.mcp.json` |
| MiniMax Code / AutoClaw | Project `.mcp.json`, or the path shown in the client's MCP settings |

The object under `mcpServers` is identical in every case, except ZCode's
`.zcode/config.json`, which nests it under `mcp.servers`. For automatic merges
with backups, run `python configure_mcp.py --install <ide>` from `backend/`;
see [docs/mcp-ide-setup.md](mcp-ide-setup.md) for the full preset list.

## Behaviour and options

- **Autostart.** If the app is not running, the MCP server starts the backend itself on a free loopback port and shuts it down when the IDE disconnects. Set `VECTOR_STUDIO_AUTOSTART=0` to require a running app instead.
- **Use an existing instance.** Set `VECTOR_STUDIO_URL=http://127.0.0.1:8000` (or your own port) to talk to an app you already started.
- **IDE-scoped environment.** Put these under an `env` key in the MCP config when needed:

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "C:/path/to/backend/.venv/Scripts/python.exe",
      "args": ["C:/path/to/backend/mcp_server.py"],
      "env": {
        "VECTOR_STUDIO_URL": "http://127.0.0.1:8000",
        "VECTOR_STUDIO_AUTOSTART": "0"
      }
    }
  }
}
```

- **Private/local providers.** The same SSRF guard applies. Loopback or private provider URLs require `ALLOW_LOCAL_PROVIDERS=true` on the backend.
- **Credentials.** Provider keys stay in the backend database. `list_providers` only returns masked values; `discover_models` scrubs the resolved key from upstream error text.

## Example prompt

> Using ai-vector-studio, vectorise `C:\art\logo.png` into SVG with a 6-colour palette and save it to `C:\art\logo.svg`.

The assistant will call `list_providers` → `vectorize_image` → `export_svg`. For a real model you must have configured a provider in Settings first; the deterministic mock works out of the box for trying the workflow.

## Verification performed

- 14 protocol/tool tests (`backend/tests/test_mcp_server.py`) covering `initialize`, version negotiation (`2024-11-05`, `2025-03-26`, `2025-06-18`), capability probes, `tools/list`, notifications, `ping`, tool errors as `isError` content, the full vectorise pipeline, export-to-file and a line-delimited session with a malformed line.
- 3 config-generator tests (`backend/tests/test_configure_mcp.py`) covering the canonical document, merge-with-backup idempotency and ZCode's nested `mcp.servers` key.
- Live stdio probe against a running backend: `initialize` → `2024-11-05` / `ai-vector-studio 0.2.0`, `tools/list` → 6 tools, `list_providers` returned both mock providers.
- Cold-start probe with no `VECTOR_STUDIO_URL`: the server spawned a backend on a free port, waited for `/health`, then served `list_providers`, and terminated the child on exit.

**Unverified:** launching the frozen MCP executable from an actual installed copy on a clean machine, and third-party IDE clients' exact config-file schemas (they vary by version; the `mcpServers` object itself is standard).
