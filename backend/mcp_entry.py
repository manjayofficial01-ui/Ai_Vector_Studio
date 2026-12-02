"""PyInstaller entry point for the standalone Ai_Vector_Studio MCP server.

Built by package_backend.py into runtime/ai-vector-studio-mcp[.exe] so a
Windows installer user can point an IDE at a single executable without
installing Python.
"""

from __future__ import annotations

from app.mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
