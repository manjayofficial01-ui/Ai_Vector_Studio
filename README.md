# Ai_Vector_Studio

Ai_Vector_Studio is a local-first, model-agnostic AI image-to-vector workspace. Upload a raster image, stream editable SVG from any configured multimodal model, inspect and edit layers, compare fidelity, replay generation, and export production-ready vector files with measured palettes and provenance.

![License](https://img.shields.io/badge/license-MITNC--1.0-green)
![Version](https://img.shields.io/badge/version-0.3.8-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
[![Live demo](https://img.shields.io/badge/live-demo-0b7285)](https://ai-vector-studio-web.vercel.app)

> **Try it online:** [ai-vector-studio-web.vercel.app](https://ai-vector-studio-web.vercel.app) — the full workspace running in your browser. It defaults to an **OpenAI-compatible provider**: add your own base URL, model and API key in **Settings**, then vectorize. The built-in deterministic tracer remains available as a no-key fallback. The hosted demo uses ephemeral storage, so projects, uploads and provider settings are not persisted across function restarts. For durable data, run the desktop app or the self-hosted stack.

> **On Anna:** [`@manjaydongol/ai-vector-studio`](https://anna.partners/developer) is the Anna-native edition in [`anna-app/`](anna-app/). It runs inside Anna with **no API key** — image-to-SVG uses Anna's built-in AI through `anna.llm.complete`. It includes a measured artifact certificate, accessible SVG semantics, layer and code editing with undo/redo, source/result comparison with descriptive fidelity metrics, run provenance, and SVG/PNG/JSON export. The feature update is being prepared as v0.2.0; v0.1.0 remains in review.

![Ai_Vector_Studio workspace](docs/product/live-test/workspace.png)

## Screenshots

| Workspace | Settings |
|---|---|
| ![Workspace](docs/product/live-test/workspace.png) | ![Settings](docs/product/live-test/settings.png) |

| Code view | Responsive shell |
|---|---|
| ![Code view](docs/product/live-test/code.png) | ![Responsive](docs/product/live-test/responsive.png) |

| Interactive editor |
|---|
| ![Interactive editor](docs/product/live-test/edit.png) |

## Features

- **Image ingestion** — PNG, JPEG, WebP, BMP and TIFF; signature validation, EXIF handling, pixel/size limits, drag-and-drop, clipboard paste and procedural samples.
- **Model-agnostic providers** — deterministic mock, OpenAI-compatible multimodal chat, native image-to-SVG REST and custom REST adapters. Provider capabilities gate the UI.
- **Local AI models** — talk to runtimes on your own machine (Ollama, LM Studio, llama.cpp server, Jan, LiteLLM, vLLM, SGLang) with a keyless loopback-only adapter, one-click runtime detection on well-known ports and model autodiscovery from each runtime's `/v1/models`.
- **Automatic model discovery** — enter a base URL and API key and the model identifier autocompletes from the provider's own `/models` catalogue, with a refresh control and a manual fallback for endpoints that do not expose one. The probe reuses the stored key when editing, runs behind the same SSRF guard as generation, and never returns the credential.
- **Real streaming** — SSE token/chunk streaming, live sanitized preview, stop, resume, bounded continuation takes and a circuit breaker.
- **Editable SVG** — CodeMirror source editor, format/find/replace, layer tree, visibility/lock controls, property editing, reorder, duplicate and delete.
- **Artifact contract** — deterministic colour-count enforcement, measured certificate (colours, nodes, paths, gradients, true-vector status, palette ΔE), accessible SVG semantics, optimiser and server-authored export provenance.
- **Parametric head (S1)** — a deterministic, side-effect-free head rig renders certified SVG from pose and stylisation controls; no provider call, generation row or demographic inference is involved. See [docs/product/PARAMETRIC-HEAD-BRAIN-BLUEPRINT.md](docs/product/PARAMETRIC-HEAD-BRAIN-BLUEPRINT.md).
- **Compare and replay** — side-by-side, slider, overlay and difference views; replay of the actual streamed generation with WebM export where supported.
- **Export profiles** — SVG, compact SVG, browser SVG, SVGZ, true vector PDF, EPS, DXF (CAD/laser), ASE (Adobe swatches), PNG, JPEG, WebP, TIFF (300 DPI metadata), BMP, layered PSD (each top-level SVG element becomes a Photoshop layer; hidden layers keep their pixels with the hidden flag, plus a flattened composite), ICO (256px favicon), raw model text and project JSON. PDF and EPS support print bleed; server-side formats keep vector geometry and re-run the security boundary.
- **Print preparation** — named spot colours with CIELAB snapping and separation metadata, knockout/overprint flags, deterministic preflight (open paths, min stroke/gap, tiny objects, live text, raster content, colour-count and white-underbase checks) reported on the artifact certificate.
- **Cutting workflows** — centreline tracing with Zhang-Suen skeletonisation, kerf compensation and stroke-only cut layers for vinyl/laser cutters; conservative circle/ellipse/rectangle primitive fitting and linear-gradient fitting during outline tracing.
- **Image preprocessing** — auto-crop, deskew, background removal and 2–4× upscale with recorded transform metadata.
- **Batch automation** — server-side batch records with bounded concurrency, generation reuse, ZIP download with `manifest.json`, scoped API keys (`read`, `generate`, `export`, `admin`) hashed at rest, and the `avel` CLI for directory vectorisation, folder watching and offline tracer benchmarks.
- **Desktop app** — Electron shell with sandboxed preload, native file dialogs, persistent window state, offline font bundle and bundled FastAPI backend.
- **Local persistence** — SQLite projects, images, generations, events, revisions and checkpoints. API keys stay server-side.
- **Accessible UI** — keyboard focus management, tab semantics, visible focus rings, measured WCAG AA contrast, light/dark themes and reduced-motion support.
- **MCP server** — drive the whole workspace from Claude Desktop, Cursor, VS Code, Windsurf or any MCP-capable IDE over stdio: list providers, discover models, vectorise an image, inspect a generation and export SVG. See [docs/mcp.md](docs/mcp.md).

## Installation

### Windows installer

1. Download `Ai_Vector_Studio.Setup.0.3.8.exe` (147.6 MB) from the [v0.3.8 release](https://github.com/manjayofficial01-ui/Ai_Vector_Studio/releases/tag/v0.3.8).
2. Run the installer and choose an installation directory.
3. Launch **Ai_Vector_Studio** from the Start menu or desktop shortcut.

The current installer is unsigned, so Windows SmartScreen may show a warning. Choose **More info → Run anyway** only if you trust the source and have verified the checksum.

SHA-256 for the 0.3.8 installer:

```text
a6b2403b326b3ecb1fefc4fec6f6219ff3f254795e626324700cd64263e8a1cc
```

### Run from source

Prerequisites: Git, Node.js 20+, Python 3.11+ and (recommended) `uv`.

```bash
git clone https://github.com/manjayofficial01-ui/Ai_Vector_Studio.git
cd Ai_Vector_Studio

# Backend
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[test]"    # Windows
# .venv/bin/python -m pip install -e ".[test]"      # macOS / Linux
.venv/Scripts/python -m uvicorn app.main:app --port 8000

# Frontend (new terminal)
cd ../frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### Docker

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:5173`.

## Quick start

1. Open **Settings** and add the **Deterministic mock** provider, or configure a real multimodal endpoint.
2. Upload an image or choose a sample.
3. Click **Vectorize**.
4. Inspect **Preview**, **Code**, **Replay** and **Compare**.
5. Edit layers or source, then export SVG, PNG, JPEG, WebP, TIFF, PSD or PDF.

Mock mode is deterministic and is not AI. Real inference requires a configured provider; no model weights are bundled.

## Use from your IDE (MCP)

Ai_Vector_Studio ships an MCP stdio server, so an AI assistant inside your editor can vectorise images and export SVG without opening the desktop app. The server starts the backend automatically on a free local port if the app is not already running.

**From a source checkout** (after `pip install -e .` in `backend/`):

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

**From the Windows installer** (no Python required):

```json
{
  "mcpServers": {
    "ai-vector-studio": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Ai_Vector_Studio\\resources\\backend\\runtime\\ai-vector-studio-mcp.exe"
    }
  }
}
```

That is the default per-user install path; substitute your chosen directory. Tools: `list_providers`, `discover_models`, `vectorize_image`, `get_generation`, `export_svg`, `validate_svg`. Config locations, environment options and an example prompt are in [docs/mcp.md](docs/mcp.md).

For WorkBuddy, ZCode, Qoder, Antigravity, MiniMax and AutoClaw, run `python configure_mcp.py --install <ide>` from `backend/` to merge the server into the right config file (with a backup). See [docs/mcp-ide-setup.md](docs/mcp-ide-setup.md) for presets, exact paths and verification.

## Command-line batch (`avel`)

The backend installs a CLI alongside the MCP server (`pip install -e .` in `backend/`):

```bash
# One-shot: vectorise every image in a folder and unzip results + manifest.json
avel ./artwork --out ./results --format svg,dxf

# Watch a drop folder and vectorise new images as they appear
avel watch ./dropbox --out ./results --interval 5

# Measure the offline tracer's fidelity and speed (no server or key needed)
avel benchmark ./samples --modes outline,centerline --out ./benchmark
```

Point `--api` at a hosted instance and pass `--token` (or `AVEL_TOKEN`) with a scoped API key created via `POST /api/v1/keys` (`read`, `generate`, `export`, `admin` scopes). Keys are stored SHA-256 hashed and can be revoked immediately.

## Configuration

Provider credentials stay in the backend database and are never exposed to the renderer. Configure models in **Settings → New provider**. Most gateways, including OpenAI-compatible services such as xKiro, use the same adapter:

```text
Type:       openai-compatible
Base URL:   https://api.openai.com/v1   (or your gateway's /v1 endpoint)
Model:      the served model identifier
API key:    stored server-side; use EMPTY for local servers that require a placeholder
```

For localhost or private-network inference, set `ALLOW_LOCAL_PROVIDERS=true` in `backend/.env`. See [docs/custom-models.md](docs/custom-models.md) for OpenAI-compatible setup, native image-to-SVG adapters, and optional server-side `api_key_env` bootstrapping (including the xKiro example).

Provider keys entered in Settings are encrypted at rest with Fernet; the data key is generated with 0600 permissions next to the database unless `KEY_ENCRYPTION_KEY` is set. The packaged desktop app generates a per-launch API token and passes it to the renderer through the isolated preload bridge. Hosted deployments must set `API_TOKEN` and inject it into the web client; tokenless requests are accepted only from loopback. Edit history is capped at 100 snapshots, undo/redo is available with Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z, and edits autosave as immutable revisions.

## Build the desktop installer

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop]"
.venv/Scripts/python package_backend.py

cd ../frontend
npm install
npm run electron:build
```

The installer is written to `frontend/release/`. To choose a separate output directory:

```bash
npm run electron:build -- --config.directories.output=release-0.2.0 --win nsis
```

## Tech stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Zustand, CodeMirror 6, Lucide icons.
- **Backend:** FastAPI, Pydantic, aiosqlite, Pillow, NumPy, defusedxml, httpx, Uvicorn, cryptography, ezdxf, reportlab and svglib.
- **Desktop:** Electron 33 with context isolation, sandboxed preload and native IPC.
- **Testing:** Vitest + Testing Library; pytest.

## Verification status

- Backend: **159 tests passing** (run from `backend/`, not the repo root).
- Frontend: **57 tests passing**, typecheck/lint clean, production build clean.
- Renders verified at exact viewports — 1440×900, 1536×900, 1280×900, 1024×900, 768×1024, 500×900, 375×812 and 320×800. At 375 and 320 the document and body scroll widths equal the viewport, so there is no page-level horizontal overflow.
- Windows NSIS installer 0.3.8 built (`Ai_Vector_Studio Setup 0.3.8.exe`, 154,742,230 bytes, unsigned); the bundled backend answers `/health` with version 0.3.8 and `/api/v1/export` answers 200. Every save entry point (quick Download SVG button and the Export menu) opens the native dialog with the full format list (SVG, SVGZ, PDF, EPS, DXF, ASE, PNG, JPEG, WebP, TIFF, BMP, PSD, ICO, TXT, JSON) and re-encodes when the type changes. Frontend bundle cleaned: stable asset names prevent stale chunks from accumulating (23 MB of dead bundles removed from the installer). Frontend 89 tests pass.
- Real local-runtime generation (live Ollama/LM Studio), clean-machine install/launch, code signing, screen-reader output and Docker runtime remain unverified.

## Web deployment (Vercel)

`vercel.json` defines two Vercel Services: the Vite frontend (`frontend/`) and the FastAPI backend (`backend/`). Requests to `/api/*` and `/health` route to the Python service; everything else goes to the static site. `backend/requirements.txt` pins the serverless dependencies and `.vercelignore` keeps local virtualenvs, packaged Python runtimes, release installers and test data out of the upload.

Production environment variables:

| Variable | Purpose |
|---|---|
| `API_TOKEN` | Server-side API token required by `SecurityMiddleware` |
| `VITE_PUBLIC_API_TOKEN` | Same token, injected into the browser build for the public demo |
| `VITE_HOSTED_DEMO` | Set to `true` to select the OpenAI-compatible provider by default |
| `DATA_DIR` | Writable data root — use `/tmp/...` on serverless |
| `ALLOWED_ORIGINS` | JSON array of allowed browser origins |

Deploy with `vercel --prod` from the repository root. The public demo uses ephemeral `/tmp` storage, so projects, uploaded images, generations and provider settings are reset when serverless instances recycle. The desktop app and the Docker stack remain the durable, private options.

## Author / Publisher

**Manjay Dongol**  
Country: **Nepal**  
Website: [github.com/manjayofficial01-ui/Ai_Vector_Studio](https://github.com/manjayofficial01-ui/Ai_Vector_Studio)

## License

Released under the **MITNC-1.0 License**. See [LICENSE](LICENSE).

Copyright © 2026 Manjay Dongol.
