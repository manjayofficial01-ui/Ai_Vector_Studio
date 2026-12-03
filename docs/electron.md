# Electron desktop build

Ai_Vector_Studio ships two front ends from one codebase: the browser app and an Electron desktop app. The desktop shell owns the window and native integrations; all reconstruction logic stays in the existing FastAPI backend.

## Architecture

```
Electron main process (frontend/electron/main.cjs)
├─ spawns backend (uvicorn in dev, bundled binary in production)
├─ waits for /health on 127.0.0.1
├─ loads Vite dev server (dev) or backend-served dist (packaged)
├─ native menu + native file dialogs via preload bridge
└─ persists window bounds under app.getPath('userData')

Renderer (React)
└─ window.desktopApi — typed IPC only; no Node APIs, contextIsolation on, sandbox on
```

Security settings: `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and a CSP that allows only local scripts, styles, images/fonts and localhost dev sockets. Model output is still sanitized by the existing SVG boundary; Electron adds no trust.

## Development

From `frontend/`:

```bash
npm install
npm run electron:dev
```

This starts Vite on 5173 and Electron, which reuses or starts the backend on 8000. Renderer reloads come from Vite; backend code changes still require a backend restart.

If you already run the backend yourself, `npm run electron:start` is enough once Vite is up.

## Native integrations

- **Open image** — File → Open Image… or the left sidebar button uses a native dialog. The file is read in the main process and its bytes travel to the renderer over IPC as a typed array, then go through the normal upload API.
  The bytes are deliberately *not* sent as a `data:` URL: the desktop CSP restricts `connect-src` to local origins, so re-reading a `data:` URL with `fetch()` is refused by Chromium and the selection silently does nothing.
- **Save exports** — all blob/text downloads use a native Save dialog in Electron. Browser downloads remain unchanged.
- **Menu** — New Project (Ctrl/Cmd+N), Open Image (Ctrl/Cmd+O), Vectorize (Ctrl/Cmd+Enter), Stop (Ctrl/Cmd+.).
- **Window state** — size, position and maximized state persist in `window-state.json` under the OS user-data directory.
- **Fonts** — Inter and JetBrains Mono are bundled via `@fontsource`; no network font request is made, so the app works offline.

## Packaging

```bash
# optional but recommended: build a self-contained backend executable
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop]"     # Windows
.venv/bin/python -m pip install -e ".[desktop]"         # macOS/Linux
.venv/Scripts/python package_backend.py

cd ../frontend
npm run electron:build        # installer in frontend/release/
npm run electron:pack         # unpacked directory only
```

`package_backend.py` produces `backend/runtime/ai-vector-studio-backend.exe` (or the POSIX equivalent). Electron loads that binary from packaged resources. If it is absent, Electron falls back to a system `python` on PATH with the bundled backend source — usable on developer machines, not a self-contained install.

The same script also produces `backend/runtime/ai-vector-studio-mcp.exe` — a standalone MCP stdio server so an IDE can drive the app without a Python install. Both binaries are copied into `resources/backend/runtime/` by `extraResources`; `runtime/build/**` and `runtime/build-mcp/**` are filtered out. See [docs/mcp.md](mcp.md) for IDE configuration.

Packaged targets: Windows NSIS, macOS DMG, Linux AppImage. Update the `build` block in `frontend/package.json` to change appId, icon or targets.

## Data locations

| Platform | User data |
|---|---|
| Windows | `%APPDATA%/Ai_Vector_Studio` |
| macOS | `~/Library/Application Support/Ai_Vector_Studio` |
| Linux | `~/.config/Ai_Vector_Studio` |

Projects, images and SQLite live under `<user data>/data/`. API keys remain in the backend database and are never exposed to the renderer.

## Verification performed

- `npm run electron:pack` produced `frontend/release/win-unpacked/Ai_Vector_Studio.exe` with `resources/app.asar`, `resources/backend` and `resources/frontend-dist`. A repack with the bundled backend used a fresh output directory (`frontend/release-final/win-unpacked`) because the first output's `app.asar` was held by another process in this environment.
- `package_backend.py` produced `backend/runtime/ai-vector-studio-backend.exe`; launched standalone with `--host`/`--port`, it answered `/health`, served the packaged SPA at `/` and served `/api/v1/providers`.
- Renderer typecheck, 10 frontend tests and the Vite production build pass after the Electron integration.
- **0.2.0 installer (observed 2026-12-03):** `npx electron-builder --config.directories.output=release-ai-0.2.0 --win nsis` produced `frontend/release-ai-0.2.0/Ai_Vector_Studio Setup 0.2.0.exe` (143,467,928 bytes / 136.8 MB, SHA-256 `002fd2f1405223a5187bb73e478d49b683125325ee5d98ae0498d58e87386290`). Embedded metadata reads ProductName `Ai_Vector_Studio`, ProductVersion `0.2.0`, CompanyName `Manjay Dongol`, LegalCopyright `Copyright © 2026 Manjay Dongol`. The bundled backend was rebuilt first and answered `/health` (`{"status":"ok","service":"ai-vector-studio","version":"0.2.0"}`) and `/api/v1/providers` on a smoke-test port. The installer is unsigned (`NotSigned`); no signing certificate is configured.
- **Packaged launch is UNVERIFIED in this environment (observed 2026-12-03).** `Ai_Vector_Studio.exe` exits with code 0 without creating a window. A minimal Electron probe reproduces it: the host sets `ELECTRON_RUN_AS_NODE=1`, so `electron.exe` reports `Node.js v20.18.0` and fails with `MODULE_NOT_FOUND: 'electron'`. The pre-rename build exits identically, so this is a harness constraint rather than a rebrand regression. Clean-machine install and launch remain unverified.
- **0.3.0 installer (observed 2026-12-03):** `npm run electron:build -- --config.directories.output=release-0.3.0 --win nsis` produced `frontend/release-0.3.0/Ai_Vector_Studio Setup 0.3.0.exe` (144,114,378 bytes / 137.4 MB, SHA-256 `24c144f6e89dbca8e2b8fc8a6c60b0785c8bf2d850115e9db4775cde3d5e1895`). Embedded metadata reads ProductName `Ai_Vector_Studio`, ProductVersion/FileVersion `0.3.0`, CompanyName `Manjay Dongol`, LegalCopyright `Copyright © 2026 Manjay Dongol`; signing is skipped (`no signing info identified`). The rebuilt backend binary answered `/health` with version `0.3.0`, served `/api/v1/providers`, and returned a measured certificate from `POST /api/v1/head/render` (digest `sha256:0e743decaa9a0ecf`, 4 colours, 183 nodes). The installer bundle includes the `HeadPane` chunk. GUI launch from the installer remains UNVERIFIED.
- **0.3.1 installer (observed 2026-12-04):** PyInstaller binaries rebuilt from the 0.3.1 sources, then `npm run electron:build -- --config.directories.output=release-0.3.1 --win nsis` produced `frontend/release-0.3.1/Ai_Vector_Studio Setup 0.3.1.exe` (145,686,523 bytes / 138.9 MB, SHA-256 `27aa37e4927b5bb49052b44e537d7f5241b090c8922322f0d125df0327534183`). Embedded metadata reads ProductName `Ai_Vector_Studio`, ProductVersion/FileVersion `0.3.1`, CompanyName `Manjay Dongol`; signing is skipped (`no signing info identified`). The packaged backend answered `/health` with version `0.3.1` and `/api/v1/providers`, and served the packaged frontend at `/` with the favicon link. The window and taskbar icon are now set explicitly from `frontend/assets`. GUI launch from the installer and code signing remain UNVERIFIED.

## Image input

Three ways to supply a source image, all sharing one upload path:

| Path | Desktop | Browser |
| --- | --- | --- |
| Native file dialog | File → Open Image… or the sidebar button | "Browse files" button |
| Drag & drop | onto the drop zone | onto the drop zone |
| Clipboard paste | Ctrl+V | Ctrl+V |

A selection is validated before upload (non-empty, supported image type, size limit read from `GET /api/v1/config/public`) and every failure is reported in the notification area — a rejected file never fails silently.

## Known limits

- The Windows unpacked build was verified; NSIS/DMG/AppImage installers and a GUI launch were not executed in the build environment.
- In packaged mode the backend port is chosen dynamically. A local provider URL such as `http://127.0.0.1:10000/v1` still requires `ALLOW_LOCAL_PROVIDERS=true`.
- PDF export uses the system print dialog from a child window; output depends on the OS print stack.
- Auto-updates are not configured.
- If `package_backend.py` was not run, the packaged app falls back to a system `python` and will show a clear startup error if dependencies are missing.
