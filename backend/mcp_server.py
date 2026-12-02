"""Launcher for the Ai_Vector_Studio MCP server.

IDEs start this file over stdio, for example:

    "command": "python",
    "args": ["C:/path/to/Ai_Vector_Studio/backend/mcp_server.py"]

It is a thin wrapper so the file works whether the package is installed in
editable mode or the repository is used directly.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.mcp.server import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
