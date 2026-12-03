"""Generate or install Ai_Vector_Studio's MCP config for any MCP-capable IDE.

The application already ships a stdio MCP server (``mcp_server.py``). This
helper only solves the last mile: every IDE has its own config file and some
(like ZCode) use a different JSON key.

Examples
--------
    python configure_mcp.py --print
    python configure_mcp.py --list
    python configure_mcp.py --install workbuddy zcode-workspace
    python configure_mcp.py --config /path/to/custom/mcp.json
    python configure_mcp.py --export-dir ../mcp-config

All operations are idempotent: an existing ``ai-vector-studio`` entry is
replaced, every other server in the file is preserved, and a ``.bak`` copy is
written before a file is modified.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

SERVER_NAME = "ai-vector-studio"
BACKEND_DIR = Path(__file__).resolve().parent
WORKSPACE = BACKEND_DIR.parent
SCRIPT = BACKEND_DIR / "mcp_server.py"

VENV_PYTHON = (
    BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    if os.name == "nt"
    else BACKEND_DIR / ".venv" / "bin" / "python"
)
PYTHON = VENV_PYTHON if VENV_PYTHON.is_file() else Path(sys.executable)


# ---------------------------------------------------------------------------
# Canonical server entry
# ---------------------------------------------------------------------------

def server_entry() -> dict[str, Any]:
    """The mcpServers entry understood by all clients on this machine."""
    return {
        "command": str(PYTHON),
        "args": [str(SCRIPT)],
        "env": {},
    }


def config_document(key: str = "mcpServers") -> dict[str, Any]:
    """Return a complete config document for the requested JSON key style."""
    node: dict[str, Any] = {}
    current = node
    parts = key.split(".")
    for part in parts[:-1]:
        current[part] = {}
        current = current[part]
    current[parts[-1]] = {SERVER_NAME: server_entry()}
    return node


# ---------------------------------------------------------------------------
# IDE presets
# ---------------------------------------------------------------------------

def _claude_desktop_config() -> Path:
    if os.name == "nt":
        base = Path(os.getenv("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return base / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def presets(workspace: Path) -> dict[str, tuple[Path, str, str]]:
    """name -> (config path, servers key, human label)."""
    return {
        "workbuddy": (Path.home() / ".workbuddy-ai" / "mcp.json", "mcpServers", "WorkBuddy IDE"),
        "cursor": (Path.home() / ".cursor" / "mcp.json", "mcpServers", "Cursor (user scope)"),
        "windsurf": (Path.home() / ".codeium" / "windsurf" / "mcp_config.json", "mcpServers", "Windsurf"),
        "claude-desktop": (_claude_desktop_config(), "mcpServers", "Claude Desktop"),
        "vscode": (workspace / ".vscode" / "mcp.json", "mcpServers", "VS Code (workspace scope)"),
        "qoder": (Path.home() / ".mcp.json", "mcpServers", "Qoder (user scope)"),
        "zcode-user": (Path.home() / ".zcode" / "cli" / "config.json", "mcp.servers", "ZCode (user scope)"),
        "zcode-workspace": (workspace / ".zcode" / "config.json", "mcp.servers", "ZCode (workspace scope)"),
        "zcode-agents": (workspace / ".agents" / "mcp.json", "mcpServers", "ZCode / agents-compatible config"),
        "antigravity": (Path.home() / ".gemini" / "antigravity" / "mcp_config.json", "mcpServers", "Google Antigravity"),
        "antigravity-workspace": (workspace / ".mcp.json", "mcpServers", "Antigravity (project .mcp.json)"),
        "minimax": (workspace / ".mcp.json", "mcpServers", "MiniMax Code / generic .mcp.json"),
        "autoclaw": (workspace / ".mcp.json", "mcpServers", "AutoClaw / OpenClaw-style generic config"),
    }


# ---------------------------------------------------------------------------
# File handling
# ---------------------------------------------------------------------------

def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path} is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object, got {type(data).__name__}")
    return data


def _merge(doc: dict[str, Any], key: str) -> dict[str, Any]:
    parts = key.split(".")
    node = doc
    for part in parts[:-1]:
        existing = node.get(part)
        if existing is None:
            existing = {}
            node[part] = existing
        if not isinstance(existing, dict):
            raise ValueError(f"Cannot merge into {key!r}: {part!r} is not an object")
        node = existing
    leaf = parts[-1]
    servers = node.get(leaf)
    if servers is None:
        servers = {}
        node[leaf] = servers
    if not isinstance(servers, dict):
        raise ValueError(f"Cannot merge into {key!r}: {leaf!r} is not an object")
    servers[SERVER_NAME] = server_entry()
    return doc


def _write(path: Path, doc: dict[str, Any], backup: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if backup and path.is_file():
        path.with_suffix(path.suffix + ".bak").write_text(
            path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def install(path: Path, key: str, backup: bool = True) -> None:
    doc = _merge(_load(path), key)
    _write(path, doc, backup)
    print(f"installed {SERVER_NAME} -> {path} (key: {key})")


def export_configs(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, (_path, key, label) in presets(WORKSPACE).items():
        target = directory / f"{name}.json"
        _write(target, config_document(key), backup=False)
        print(f"exported {label:<42} -> {target}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="preset names to install (see --list)")
    parser.add_argument("--install", nargs="+", metavar="IDE", help="install into one or more presets")
    parser.add_argument("--list", action="store_true", help="list presets and their target paths")
    parser.add_argument("--print", action="store_true", dest="print_config", help="print the canonical config")
    parser.add_argument("--key", default="mcpServers", help="server key for --config (default: mcpServers)")
    parser.add_argument("--config", type=Path, help="install into an arbitrary JSON config file")
    parser.add_argument("--export-dir", type=Path, help="write one ready-to-copy config per IDE here")
    parser.add_argument("--workspace", type=Path, default=WORKSPACE, help="workspace root for project-level presets")
    parser.add_argument("--no-backup", action="store_true", help="do not create .bak files")
    args = parser.parse_args(argv)

    if args.print_config:
        print(json.dumps(config_document(), indent=2, ensure_ascii=False))
        return 0

    if args.list:
        print(f"python: {PYTHON}\nscript: {SCRIPT}\n")
        for name, (path, key, label) in presets(args.workspace).items():
            print(f"{name:<22} {label:<42} {path}  [key: {key}]")
        return 0

    if args.export_dir:
        export_configs(args.export_dir)

    if args.config:
        install(args.config, args.key, backup=not args.no_backup)

    known = presets(args.workspace)
    names = [*args.names, *(args.install or [])]
    invalid = [name for name in names if name not in known]
    if invalid:
        parser.error(f"unknown preset(s): {', '.join(invalid)}. Run --list to see valid names.")

    for name in names:
        path, key, _label = known[name]
        install(path, key, backup=not args.no_backup)

    if not (args.print_config or args.list or args.export_dir or args.config or names):
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
