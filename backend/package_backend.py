"""Build the self-contained backend executable used by the Electron package.

Usage:
    pip install -e ".[desktop]"
    python package_backend.py

The resulting binary is written to backend/runtime/ai-vector-studio-backend[.exe].
Electron looks for that path inside its packaged resources.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
NAME = "ai-vector-studio-backend"


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is required. Install it with: pip install -e '.[desktop]'")
        return 1

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--name",
        NAME,
        "--distpath",
        str(RUNTIME / "dist"),
        "--workpath",
        str(RUNTIME / "build"),
        "--specpath",
        str(RUNTIME),
        "--collect-all",
        "aiosqlite",
        "--collect-all",
        "PIL",
        "--collect-all",
        "defusedxml",
        "--collect-all",
        "httpx",
        "--collect-all",
        "numpy",
        "--collect-all",
        "pydantic",
        "--collect-all",
        "uvicorn",
        str(ROOT / "desktop_entry.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)

    suffix = ".exe" if sys.platform == "win32" else ""
    source = RUNTIME / "dist" / f"{NAME}{suffix}"
    target = RUNTIME / f"{NAME}{suffix}"
    shutil.copy2(source, target)
    print(f"Backend executable: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
