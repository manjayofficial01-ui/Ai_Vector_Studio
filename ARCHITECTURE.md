# Vector Studio — Architecture

## Direction

Upload → understand → generate → render → inspect/edit → replay → export.

The frontend never imports provider code. The backend owns credentials, inference, file storage, and the authoritative SVG validation. Both sides share a typed event contract over Server-Sent Events.

```
Browser (Vite/React/TS)
  └─ api client ── SSE ──► FastAPI
                             ├─ ingestion → preprocessing
                             ├─ provider registry → adapter (capability-gated)
                             ├─ prompt builder → generation orchestrator
                             ├─ SVG security/validation/repair/optimize
                             ├─ fidelity + semantic parse
                             ├─ replay event store
                             └─ SQLite + local file store
```

## Engine responsibility map

| # | Engine | Location | Contract / notes |
|---|---|---|---|
| 1 | Image ingestion | `backend/app/engines/ingestion.py` | Signature checks, Pillow decode, pixel/limit guards |
| 2 | Preprocessing | `backend/app/engines/preprocessing.py` | Profiles incl. reference 2048²/gray127/alpha→white; returns metadata |
| 3 | Model-provider adapter | `backend/app/engines/providers/` | Base class + mock, OpenAI-compatible, native-SVG reference |
| 4 | Prompt construction | `backend/app/engines/prompting.py` | System prompt from spec; minimal native prompt; optional scene plan |
| 5 | Scene interpretation | `backend/app/engines/scene.py` | Structured plan for complex images; skipped for simple ones |
| 6 | SVG synthesis | `backend/app/engines/synthesis.py` | Normalizes raw model text to one SVG document |
| 7 | Streaming generation | `backend/app/engines/generation.py` | Async generator of typed SSE events with seq numbers |
| 8 | Continuation/recovery | `backend/app/engines/continuation.py` | Take planning, safe-merge checks, circuit breaker |
| 9 | Incremental rendering | `frontend/src/engines/incrementalSvg.ts` | Tokenizer + temporary close tags; sanitized preview only |
| 10 | SVG parsing/security | `backend/app/engines/svg_security.py` | defusedxml, allow-lists, limits |
| 11 | Validation/repair | `backend/app/engines/validation.py` | Errors, syntax repair, incomplete labeling |
| 12 | Semantic layer | `backend/app/engines/semantic.py` | Scene tree from validated SVG |
| 13 | Optimization | `backend/app/engines/optimization.py` | Three presets, loss-aware |
| 14 | Fidelity evaluation | `backend/app/engines/fidelity.py` | SSIM/edge/color metrics, no invented accuracy score |
| 15 | SVG editing | `frontend/src/store/editor.ts` | Transactional revisions, source ↔ layer sync |
| 16 | Replay | `backend/app/engines/replay.py` + `frontend/src/engines/replay.ts` | Delta + checkpoint recording |
| 17 | Export | `backend/app/engines/exporting.py` | SVG profiles, raw text, PNG/JPEG/PDF/JSON |
| 18 | Persistence | `backend/app/db/` | SQLite schema, repositories, no credentials stored |

## Directory structure (planned → implemented)

```
vector-studio/
├── frontend/
│   ├── src/{api,components,engines,store,styles,types}
│   ├── index.html  package.json  vite.config.ts  tsconfig.json
├── backend/
│   ├── app/{api,core,db,engines,models,main.py}
│   ├── tests/
│   └── pyproject.toml
├── docs/product/        # PROGRESS, CONCEPT, RESEARCH, SKETCH, ROADMAP, ADRs
├── docs/                # installation, api, custom-models
├── ARCHITECTURE.md  README.md  .env.example
├── docker-compose.yml  Dockerfile.frontend  Dockerfile.backend
```

## Event contract

`job.started`, `job.queued`, `image.preprocessed`, `model.connected`, `generation.delta`, `generation.metrics`, `generation.checkpoint`, `preview.updated`, `continuation.started`, `validation.started`, `validation.warning`, `repair.started`, `generation.completed`, `generation.cancelled`, `generation.failed`.

Every event carries `{jobId, seq, type, ts, data}`. `seq` is monotonic. The client deduplicates by `(jobId, seq)` and can reconnect with `Last-Event-ID`.

## Security boundary

- Raw model output is stored as **untrusted text** and never rendered directly.
- Preview uses a client allow-list; final SVG uses server `defusedxml` + allow-list; export is re-sanitized.
- Provider URLs are restricted to configured/loopback-allowed hosts in self-hosted mode (SSRF guard).
- API keys live only in backend environment/DB, never sent to the browser.
- Uploads checked by magic bytes, decoded-pixel cap, and file-size cap.

## Honest limits of this build

- No proprietary model weights are included. Real inference requires user configuration.
- The deterministic mock provider emits real vector primitives but is **not** AI; it exists to exercise the full pipeline and tests.
- Photographic reconstruction is intentionally approximate; fidelity metrics are diagnostic, not a semantic score.
- Multi-user auth/RBAC and PostgreSQL migration are documented as upgrade paths, not shipped here.
