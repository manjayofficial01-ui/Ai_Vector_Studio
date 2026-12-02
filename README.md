# Vector Studio

A model-agnostic, local-first AI image-to-vector reconstruction studio. Upload an image, stream a real SVG generation from a configurable multimodal model, watch the artwork render progressively, then inspect, edit, replay and export the result.

This is an independent product. It is inspired by the interaction patterns of Baidu's Unlimited-SVG Works, but contains no model weights, no copied code, and no claim of reproducing that model's neural architecture.

## What is implemented

- **Image ingestion** — signature validation, EXIF handling, pixel/size bombs, original bytes preserved, drag-drop, browse, clipboard paste, procedural samples.
- **Preprocessing** — reference-compatible 2048² gray-padded profile plus square and alpha-preserving profiles, full transform metadata.
- **Providers** — deterministic mock, OpenAI-compatible multimodal chat completions, native image-to-SVG REST adapter, custom REST. Capabilities are declared and gate UI controls.
- **Generation** — true token/chunk streaming over SSE, typed events with monotonic sequence numbers, stop, resume, bounded continuation takes, circuit breaker.
- **Rendering** — incremental tokenizer produces a sanitized temporary preview; the canonical buffer is never modified.
- **SVG engines** — strict defusedxml sanitization, validation, repair, semantic layer tree, three optimization presets, visual fidelity diagnostics, export profiles.
- **Artifact contract** — optional deterministic colour-count enforcement, optimiser inside the generation path, accessible SVG semantics, a measured artifact certificate (colours, nodes, paths, gradient use, true-vector status, palette ΔE) and server-authored export provenance with no credentials.
- **Workspace** — CodeMirror source editor, layer tree and property editing, before/after comparison, genuine stream replay with WebM export, light/dark themes.
- **Persistence** — SQLite projects, images, generations, events, revisions, checkpoints. No API keys in project files.
- **Tests** — 59 backend tests and 29 frontend tests passing at the time of writing, including a full mock pipeline, unsafe-SVG rejection, palette property tests, export-provenance checks and responsive design regressions.

## Desktop app (Electron)

The same workspace also runs as a native desktop application with a managed backend process, native file dialogs, a persistent window layout and an offline font bundle.

```bash
cd frontend
npm install
npm run electron:dev          # Vite + Electron + backend
npm run electron:build        # installer in frontend/release/
```

See [docs/electron.md](docs/electron.md) for packaging, data locations and security details.

## Quick start

```bash
cp .env.example .env
docker compose up --build
# open http://localhost:5173
```

Without Docker:

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[test]"   # Windows
.venv/bin/python -m pip install -e ".[test]"       # macOS/Linux
.venv/Scripts/python -m uvicorn app.main:app --port 8000

cd ../frontend
npm install
npm run dev
```

See [docs/installation.md](docs/installation.md) for details and [docs/custom-models.md](docs/custom-models.md) for provider setup.

## First run

1. Open **Settings** → add the **Deterministic mock** provider. It is clearly labelled as mock and needs no credentials.
2. Upload a sample image or drop your own.
3. Click **Vectorize**. The Preview tab renders real vector elements as they stream.
4. Switch to **Code**, **Replay** and **Compare**; edit layers; export SVG.

To use a real model, add an OpenAI-compatible or native provider with its base URL, model id and credential. Credentials stay server-side and are masked in every response. For xKiro, you can instead set `XKIRO_BASE_URL`, `XKIRO_API_KEY` and `XKIRO_MODEL_IDS` in `backend/.env`; valid chat models are seeded at startup with an environment reference rather than a stored secret.

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Installation](docs/installation.md)
- [API reference](docs/api.md)
- [Custom model integration](docs/custom-models.md)
- [Limitations](docs/limitations.md)
- [Electron desktop build](docs/electron.md)
- [Design system](docs/product/DESIGN-SYSTEM.md)
- [Roadmap and verification status](docs/product/ROADMAP.md)
- [Artifact-contract validation](docs/product/VALIDATION.md)

## Honest status

Mock generation, streaming, validation, editing, replay and export are implemented and tested. The OpenAI-compatible adapter is now verified against live xKiro endpoints: three vision chat models produced validated SVG through real streamed inference. Electron GUI launch and Docker Compose runtime remain unverified in this environment. See [docs/limitations.md](docs/limitations.md) for the complete list of partial and untested features.
