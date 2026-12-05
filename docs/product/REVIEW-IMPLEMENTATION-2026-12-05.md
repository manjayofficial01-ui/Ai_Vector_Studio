# Review implementation report — 5 December 2026

**Objective.** Record, recommendation by recommendation, how the external review
(`Ai_Vector_Studio — Competitive, Feature-Gap & Security Review`, 20 pp.) was
implemented in the current tree, where each change lives, and which tests cover
it. Companion documents: `REVIEW-DISTILLATION-2026-12-05.md` (analysis) and
`BUG-HUNTER-REPORT-2026-12-05.md` (defect fixes, shipped in v0.3.3).

**Verification state.** Backend: full `pytest` suite green (159 tests, including
the new production/automation/local-model/benchmark suites). Frontend: `tsc`
clean, 57 Vitest tests green. Every feature below is exercised by at least one
deterministic test in this repo.

## §4.1 Offline AI model — **implemented**

| Piece | Location |
|---|---|
| Keyless loopback-only adapter (OpenAI-compatible `/v1/models` + chat probe) | `backend/app/engines/providers/local_model.py` |
| Registry entry `local-model` | `backend/app/engines/providers/registry.py` |
| Runtime scan: probes Ollama 11434, LM Studio 1234, llama.cpp 8080, Jan 1337, LiteLLM 4000, text-gen-webui 5000, vLLM 8000, SGLang 30000 on `127.0.0.1` only; user may add ports | `backend/app/engines/providers/local_manager.py`, `GET /api/v1/providers/local-runtimes` |
| Discovery accepts loopback for `local-model` even when `ALLOW_LOCAL_PROVIDERS=false` (remote `openai-compatible` stays guarded) | `backend/app/engines/providers/discovery.py` |
| Settings UI: provider type option, pre-filled Ollama default, **Detect** button that adopts the first runtime and its catalogue, keyless hint | `frontend/src/components/SettingsDialog.tsx`, `frontend/src/api/client.ts`, `frontend/src/types.ts` |

Tests: `backend/tests/test_local_model_manager.py` (loopback hard-coding, scan
against a live loopback HTTP server, scope of the endpoint, discovery parity,
remote-host rejection, keyless provider creation).

## §4.2 Production export formats — **implemented**

| Piece | Location |
|---|---|
| ASE (Adobe Swatch Exchange) binary export with valid ASEF block framing | `backend/app/engines/spot_colors.py` (`ase_bytes`), routed in `backend/app/engines/exporting.py` |
| `bleed_mm` for PDF/EPS via a page-enlarging wrapper | `backend/app/engines/exporting.py` (`_with_bleed`), `ExportRequest.bleed_mm`, passed by the export route |
| DXF layers named from `data-ink` → `data-cut` → paint | `backend/app/engines/exporting.py` |
| Export menu entry “ASE — Adobe swatches”; client download path handles base64 binaries | `frontend/src/components/TopBar.tsx`, `frontend/src/engines/export.ts` |

Tests: `backend/tests/test_production_features.py` (ASE bytes round-trip,
bleed-enlarged PDF/EPS), plus the earlier vector-format tests for PDF/EPS/DXF/SVGZ.

## §4.4 Print preparation (spot colours, knockout/overprint, preflight) — **implemented**

| Piece | Location |
|---|---|
| `SpotColor` swatches snapped to paints in CIELAB; separation metadata `vs-separations`; knockout/overprint flags emitted as inert `data-*` attributes | `backend/app/engines/spot_colors.py` (`apply_spot_colors`), wired in `backend/app/engines/assurance.py` after palette enforcement |
| Deterministic preflight: open paths, duplicate paths, min stroke, min gap, tiny objects, live text, raster content, colour count, white-underbase candidates; attached to the artifact certificate | `backend/app/engines/preflight.py` (`run_preflight`), certificate fields in `backend/app/engines/artifact.py` |
| Sanitizer allow-list for the inert production attributes (`data-ink`, `data-cut`, `data-kerf-mm`, …) | `backend/app/engines/svg_security.py` |
| Settings: spot-colour text field (`Name:#hex` pairs, optional Pantone), swatch chips, knockout/overprint toggles, preflight toggle, min-stroke/min-gap inputs | `frontend/src/components/LeftSidebar.tsx`, `frontend/src/store/useStudio.ts` |

Tests: `backend/tests/test_production_features.py` (spot mapping, preflight
blockers, certificate attachment), sanitizer allow-list assertions in the
security suite.

## §4.3 Batch automation + CLI + scoped API keys — **implemented**

| Piece | Location |
|---|---|
| Batch records with items, bounded concurrency (`max_concurrent_generations`), generation-slot reuse, restart reconciliation, ZIP + `manifest.json` download | `backend/app/core/batches.py`, tables/indexes in `backend/app/db/database.py`, routes `POST /api/v1/batches`, `GET /api/v1/batches/{id}`, `GET /api/v1/batches/{id}/download` |
| Scoped API keys: SHA-256 hashed at rest, scope map (`read`/`generate`/`export`/`admin`) derived from method+path, immediate revocation, master-token precedence, invalid-credential rejection before loopback fallback | `backend/app/db/repository.py`, `backend/app/core/security.py`, routes `/api/v1/keys` |
| `avel` CLI: `vectorize`, `watch`, `benchmark`; safe extraction (zip-slip + symlink refusal), scoped-token header, dry-run plan | `backend/app/cli.py`, entry point in `backend/pyproject.toml` |

Tests: `backend/tests/test_production_features.py` (scoped-key permission split
per scope, end-to-end batch run, manifest contents, ZIP download) and the CLI
zip-slip guard tests.

## §4.5 Undo/redo + persisted edits — **implemented (previous cycle)**

Snapshot history with `Ctrl/Cmd+Z`, `Ctrl/Cmd+Shift+Z` (`frontend/src/store/history.ts`,
`frontend/src/App.tsx`) and serialized autosave PATCHes that cannot clobber
newer edits (`frontend/src/store/useStudio.ts` autosave chain). Tests:
`frontend/src/tests/autosave.test.ts` plus store history tests.

## §4.6 Centreline tracing + kerf — **implemented**

| Piece | Location |
|---|---|
| Otsu threshold, Zhang-Suen thinning, skeleton graph walk, Douglas-Peucker simplification, kerf-offset strokes, `data-cut`/`data-kerf-mm` output | `backend/app/engines/centerline.py` |
| Selected via `GenerationSettings.trace_mode = "centerline"` in the local tracer | `backend/app/engines/providers/local_tracer.py` |
| UI: trace-mode select, kerf input, cut-layers toggle | `frontend/src/components/LeftSidebar.tsx` |

Tests: `backend/tests/test_centerline_primitives.py` (stroke-only output,
kerf attribute) and the benchmark centreline cases.

## §4.7 Primitive fitting — **implemented**

Conservative circle/ellipse/rectangle fitting for single-loop components with
residual gates (`backend/app/engines/tracer.py`, `_primitive_element`). Tests:
`backend/tests/test_centerline_primitives.py` (synthetic circle/ellipse inputs
yield fitted primitives).

## §4.8 Gradient fitting — **implemented**

Linear RGB gradient fitting with direction/residual gates, `<defs>` emission
and `url(#grad-…)` fills (`backend/app/engines/tracer.py`, `_fit_gradient`).
Tests: gradient component in `backend/tests/test_centerline_primitives.py`,
regression for the per-channel coefficient averaging in `backend/tests/test_tracer.py`.

## §4.9 Image preprocessing — **implemented**

Auto-crop, deskew, background removal and 2–4× upscale with recorded
`TransformMetadata.operations` (`backend/app/engines/preprocessing.py`), exposed
as flags on the preprocess route (`backend/app/api/v1.py`). Tests:
`backend/tests/test_production_features.py` (auto-crop, upscale, background removal).

## §4.10 Benchmark harness — **implemented**

| Piece | Location |
|---|---|
| Deterministic harness: traces each image in `outline`/`centerline`, rasterizes with resvg, scores SSIM/MAE/colour similarity via the fidelity engine, aggregates per-mode summaries, writes JSON + Markdown | `backend/app/engines/benchmark.py` |
| `avel benchmark` CLI command | `backend/app/cli.py` |
| `resvg-py` dependency pinned | `backend/pyproject.toml` |

Tests: `backend/tests/test_benchmark.py` (case/summary structure, report files,
mode/input validation, markdown rows). A measured run on a synthetic image:
outline SSIM 0.9952 / MAE 0.0052 / 1077 B / 113 ms; centreline pixel fidelity is
intentionally low (stroke-only geometry) and the report says so.

## §4.13 Build order — **respected**

Security/data-loss fixes first (Bug Hunter pass, v0.3.3), production output
second (this report §4.2/§4.4), tracing quality third (§4.6–4.8), automation
and benchmark last (§4.3/§4.10).

## Deliberately not implemented this cycle (unchanged from the review's own caveats)

- **OCR text detection** (§4.9 sub-item): the `text_preservation` setting exists
  and is honoured by providers; a deterministic OCR engine would add a heavy ML
  dependency and stays future work.
- **Bundled StarVector/OmniSVG weights** (§4.1 sub-item): licensing and
  distribution review still required; the local-model adapter is the integration
  path for self-hosted weights in the meantime.
- **Signed/notarised installers, published MCP package, Figma/Illustrator
  plugins, team/cloud collaboration** (§4.12, §7.3): require external accounts,
  certificates and marketplace review — no code can complete them locally.
