# Connect Ai_Vector_Studio to WorkBuddy, ZCode, Qoder, Antigravity, MiniMax and AutoClaw

The application's stdio MCP server lives in `backend/mcp_server.py`. The only
thing an IDE needs is a `mcpServers` entry pointing at that file. This guide
covers the exact files used by the IDEs named below and the helper that writes
them for you.

> **Reload required.** After a config file changes, restart or reload MCP in
> the IDE. In WorkBuddy, open the connector management page and **Trust** the
> new `ai-vector-studio` entry from the custom-connectors menu (top right).

## Canonical entry

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "D:\\000000 Lab\\Unlimited Vector\\backend\\.venv\\Scripts\\python.exe",
      "args": ["D:\\000000 Lab\\Unlimited Vector\\backend\\mcp_server.py"],
      "env": {}
    }
  }
}
```

The paths above are absolute for this machine. On another machine, regenerate
them with the helper instead of copying them literally.

## One-command setup

From `backend/`, using the environment that has the backend dependencies:

```bash
# show every supported preset and the exact file it writes
.venv/Scripts/python.exe configure_mcp.py --list

# install into selected IDEs (merges; never removes other servers)
.venv/Scripts/python.exe configure_mcp.py --install workbuddy zcode-workspace

# write a ready-to-copy JSON file for every IDE into ../mcp-config
.venv/Scripts/python.exe configure_mcp.py --export-dir ../mcp-config

# install into a config file at an arbitrary path
.venv/Scripts/python.exe configure_mcp.py --config "C:/path/to/ide/mcp.json"

# just print the canonical JSON
.venv/Scripts/python.exe configure_mcp.py --print
```

Every install preserves unrelated servers, is idempotent, and writes a `.bak`
copy before modifying an existing file.

## IDE config locations

| IDE | Config file | JSON key | Preset name |
|---|---|---|---|
| **WorkBuddy** | `~/.workbuddy-ai/mcp.json` | `mcpServers` | `workbuddy` |
| **ZCode** (user) | `~/.zcode/cli/config.json` | `mcp.servers` | `zcode-user` |
| **ZCode** (workspace) | `<project>/.zcode/config.json` | `mcp.servers` | `zcode-workspace` |
| **ZCode** / agents-compatible | `<project>/.agents/mcp.json` | `mcpServers` | `zcode-agents` |
| **Qoder** | `~/.mcp.json` | `mcpServers` | `qoder` |
| **Google Antigravity** | `~/.gemini/antigravity/mcp_config.json` | `mcpServers` | `antigravity` |
| **Antigravity** (project) | `<project>/.mcp.json` | `mcpServers` | `antigravity-workspace` |
| **MiniMax Code / mcode** | `<project>/.mcp.json` | `mcpServers` | `minimax` |
| **AutoClaw / OpenClaw-style** | `<project>/.mcp.json` | `mcpServers` | `autoclaw` |
| Cursor | `~/.cursor/mcp.json` | `mcpServers` | `cursor` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` | `mcpServers` | `windsurf` |
| Claude Desktop | OS-specific `claude_desktop_config.json` | `mcpServers` | `claude-desktop` |
| VS Code | `<project>/.vscode/mcp.json` | `mcpServers` | `vscode` |

Notes:

- ZCode reads `mcp.servers` from `.zcode/config.json` (workspace scope wins over
  user scope) and can also import `~/.agents/mcp.json` / `<project>/.agents/mcp.json`
  with the standard `mcpServers` key. The helper writes all three.
- Qoder also supports a CLI route: `qodercli mcp add ai-vector-studio -- <python> <mcp_server.py>`.
- MiniMax and AutoClaw do not have a single documented config path across
  versions. Their presets use the widely supported project-level `.mcp.json`.
  If your build uses a different file, open its MCP settings panel and use
  `--config <path>` with the path shown there.
- Antigravity also reads a project-level `.mcp.json`, which is why its preset
  and the generic presets resolve to the same file.

## What the assistant can do

| Tool | Purpose |
|---|---|
| `list_providers` | Show configured models with masked keys and capabilities. |
| `discover_models` | Query a provider's `/models` catalogue before setting a model id. |
| `vectorize_image` | Create a project, upload a raster image, run generation, return SVG. |
| `get_generation` | Read status and SVG of an existing generation. |
| `export_svg` | Export with provenance/certificate, optionally to a file. |
| `validate_svg` | Validate an SVG against the app's security and structure rules. |

Example prompt:

> Using ai-vector-studio, list the providers, then vectorise
> `D:\art\logo.png` with a 6-colour palette and export the SVG to
> `D:\art\logo.svg`.

The server starts the FastAPI backend on a free loopback port if nothing is
running and stops it when the IDE disconnects. To use an existing instance,
set `VECTOR_STUDIO_URL` in the entry's `env`; to require a running app, set
`VECTOR_STUDIO_AUTOSTART=0`.

## Verification

```bash
cd backend
.venv/Scripts/python.exe -m pytest tests/test_mcp_server.py tests/test_configure_mcp.py -q
.venv/Scripts/python.exe configure_mcp.py --print
```

A live handshake should negotiate `2024-11-05`, `2025-03-26` or `2025-06-18`,
list the six tools above, and answer `list_providers` without an API key of
its own.
