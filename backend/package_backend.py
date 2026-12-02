"""Build the self-contained executables used by the Electron package.

Usage:
    pip install -e ".[desktop]"
    python package_backend.py

Two binaries are written to backend/runtime/:

* ai-vector-studio-backend[.exe] — the FastAPI backend Electron launches.
* ai-vector-studio-mcp[.exe]     — a standalone MCP stdio server, so an IDE can
  drive the app without a Python installation.

Electron looks for the first path inside its packaged resources; the second is
shipped alongside it for IDE users.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
NAME = "ai-vector-studio-backend"
MCP_NAME = "ai-vector-studio-mcp"

BACKEND_COLLECT = [
    "aiosqlite",
    "PIL",
    "defusedxml",
    "httpx",
    "numpy",
    "pydantic",
    "uvicorn",
]
MCP_COLLECT = ["httpx"]


def _build(name: str, entry: str, workpath: Path, collect: list[str], hidden: list[str]) -> Path:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--name",
        name,
        "--distpath",
        str(RUNTIME / "dist"),
        "--workpath",
        str(workpath),
        "--specpath",
        str(RUNTIME),
    ]
    for package in collect:
        command.extend(["--collect-all", package])
    for module in hidden:
        command.extend(["--hidden-import", module])
    command.append(str(ROOT / entry))

    print(f"Building {name}...")
    subprocess.run(command, cwd=ROOT, check=True)

    suffix = ".exe" if sys.platform == "win32" else ""
    source = RUNTIME / "dist" / f"{name}{suffix}"
    target = RUNTIME / f"{name}{suffix}"
    shutil.copy2(source, target)
    print(f"Built: {target}")
    return target


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is required. Install it with: pip install -e '.[desktop]'")
        return 1

    _build(NAME, "desktop_entry.py", RUNTIME / "build", BACKEND_COLLECT, [])
    _build(
        MCP_NAME,
        "mcp_entry.py",
        RUNTIME / "build-mcp",
        MCP_COLLECT,
        ["app.mcp.server"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
