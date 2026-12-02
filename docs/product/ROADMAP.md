# ROADMAP — Vector Studio

| ID | Title | Type | Priority | Value | Effort | Confidence | Status | Acceptance criteria | Verification |
|---|---|---|---|---|---|---|---|---|---|
| APP-001 | Backend foundation: config, schemas, SQLite, ingestion, preprocessing | Core | P0 | High | M | High | done-verified | Signature validation, EXIF, 2048 pad, metadata | pytest: 5 preprocessing/ingestion tests + live upload |
| APP-002 | Provider adapters + mock + OpenAI-compatible + SSE | Core | P0 | High | L | High | done-verified | Real stream deltas, capabilities, mock labeled | pytest: full mock pipeline + engine tests |
| APP-003 | SVG security, validation, repair, semantic parse, optimize | Core | P0 | High | L | High | done-verified | Unsafe SVG rejected; valid SVG parsed | pytest: 10 security tests + engine tests |
| APP-004 | API routes + structured errors | Core | P1 | High | M | High | done-verified | All documented endpoints respond | pytest API tests + docs/api.md |
| APP-005 | Frontend scaffold, tokens, light/dark, app shell | Core | P1 | High | M | High | done-verified | Build passes; tokens centralized | npm run build + lint |
| APP-006 | Upload + settings + SSE client + store | Core | P1 | High | M | High | done-verified | Stream reaches store | build + store integration |
| APP-007 | Safe incremental preview + code editor sync | Core | P1 | High | L | Medium | done-verified | Partial XML never breaks preview | vitest: 5 incremental parser tests |
| APP-008 | Layers, properties, compare, replay, export | Core | P1 | Medium | L | Medium | done-verified | Editing updates source; replay scrub | vitest: 4 editor/replay tests |
| APP-009 | Fidelity metrics + scene plan + refinement hooks | Advanced | P2 | Medium | M | Medium | done-unverified | Metrics shown, not overclaimed | pytest compare endpoint; live browser check pending |
| APP-010 | Docker, env, installation/API/model docs | Release | P1 | High | M | High | done-unverified | compose config valid | files written; Docker daemon not available in session |
| APP-011 | Unit/integration/e2e tests + hardening | Release | P1 | High | L | Medium | done-verified | Suites pass; no open P0 | 24 backend + 10 frontend tests |
| APP-012 | Independent review + final report | Release | P2 | Medium | S | High | done-verified | Diff reviewed; buckets recorded | independent review + 3 P1 fixes with regression tests |

| APP-013 | Electron shell, backend process manager, native IPC/menu | Desktop | P1 | High | M | High | done-verified | main.cjs + preload.cjs syntax, packaged resources | node --check + electron-builder pack |
| APP-014 | Desktop-native frontend integration (dialogs, fonts, menu hooks) | Desktop | P1 | High | M | High | done-verified | Native open/save, self-hosted fonts | typecheck + 10 vitest tests |
| APP-015 | Self-contained backend binary for desktop package | Desktop | P1 | High | M | Medium | done-verified | Bundled exe serves health/SPA/API | standalone launch + curl |
| APP-016 | xKiro provider configuration, adapter hardening and live inference | Provider | P0 | High | M | High | done-verified | Env-only key, valid models seeded, real SSE SVG from all 3 chat models | 32 backend tests + 3 live API generations + validation/replay/export |

## Cycle 2 backlog — the artifact contract (2026-12-02)

Added after the vector-art competitive research and the Brain scoring in `docs/product/BRAIN-BLUEPRINT.md`. These items are ordered by Brain tier, not by category. `Traces` links each item to the reviewed document's inventory IDs.

| ID | Title | Type | Priority | Value | Effort | Confidence | Status | Acceptance criteria | Verification | Traces |
|---|---|---|---|---|---|---|---|---|---|---|
| APP-017 | Deterministic palette enforcement on the published artifact | Core | P0 | High | M | Medium | proposed | Given a generated SVG and a target N, the published artifact holds at most N distinct visible colours; the count is measured after quantisation and again after export; requested N, actual M and any divergence are reported, never assumed | Spike first (does quantisation degrade geometry?), then `pytest` on the quantiser plus artifact property tests | COL-01, COL-03, COL-04, QA-14, EXP-24 |
| APP-018 | Artifact certificate: measured properties on every generation | Core | P0 | High | M | Medium | proposed | Every generation carries a certificate: actual colour count, distinct fills and stops, node count, path count, element count, true-vector status, gradient and transparency usage, and fidelity against the reference; the shell and the export path read it from one place | API contract test plus a UI test asserting the certificate renders | QA-12, QA-13, QA-14, QA-17, QA-18, QA-20, QA-21 |
| APP-019 | Undo and redo for manual edits | Core | P1 | High | M | Medium | proposed | Every manual edit is reversible; the revisions store user edits, not only generated output; no edit can silently destroy the previous state | vitest on the editor store plus a regression test for the destructive overwrite | EDT-33, DOC-14 |
| APP-020 | Server-side attribute allow-list enforcement | Core | P1 | High | S | High | proposed | The server applies its own attribute allow-list; sanitizing an already-sanitized document is a fixed point; the preview and the exported file agree attribute for attribute | Property test for idempotence plus a preview-versus-export comparison test | EXP-23, QA-20 |
| APP-021 | Accessible SVG semantics on every published artifact | Core | P1 | Medium | S | Medium | proposed | Every exported SVG carries a `title`, a `desc` and a `role`; the sanitizer preserves them; the accessibility check passes on the exported bytes | Test asserting the three attributes survive sanitisation and export, plus one manual screen-reader check | — (unclaimed by every competitor reviewed) |
| APP-022 | Node and path economy in the generation path | Core | P1 | High | M | Medium | proposed | The existing optimiser runs inside the generation path under a chosen preset; the certificate reports before and after node counts and byte sizes; the user can opt out | `pytest` on the optimiser plus an artifact test | GEO-08, GEO-09, GEO-14, GEO-20 |
| APP-023 | Reference Assets port between ingest context and the Brain | Core | P2 | Medium | S | High | proposed | The Brain obtains a normalized reference through a port; the generation orchestrator no longer opens image files or reconstructs the ingest shape by hand | Architecture test forbidding file access from the orchestrator | REF-05, REF-12, PRE-18 |
| APP-024 | Artifact provenance recorded in the export | Core | P2 | Medium | S | High | proposed | Exported SVG metadata names the provider, the model, a settings digest and the generation id, and contains no credential material | Test asserting the metadata fields and the absence of secrets | DOC-13, EXP-16 |
| APP-025 | Reproducible artifact benchmark harness | Release | P1 | High | M | Medium | proposed | A fixed reference set is run end to end and scored on fidelity, contour accuracy, colour compliance, node economy, editability, gradient and transparency handling, speed and export validity, using the evaluation weights from the reviewed research | Harness plus a published baseline report with measured numbers | QA-15, QA-16, QA-17, VEC-05 |

**Not on this list, deliberately.** A classical tracing engine (Bézier fitting, contour and centreline tracing, colour-region segmentation as algorithms), a manual illustration workspace (pen, Bézier handles, boolean path operations), raster adjustment sliders, print-production colour management, and a hosted batch platform. Reasons are recorded in `docs/product/RESEARCH.md` under "Deliberately not built (updated)"; they are decisions, not omissions.

## Status key
proposed → in-progress → done-verified / done-unverified / blocked / rejected. Source of truth for this run.

`done-unverified` means the code exists but could not be exercised in this session (no Docker daemon, no browser automation, no live model endpoint). See `docs/limitations.md`.

`proposed` items in the cycle 2 table are backed by evidence, not preference: the gap analysis is `docs/research/evidence/inventory-gap.csv` (231 rows, code pointers), the claim verification is in `docs/research/evidence/verify-*.md`, and the tiering is in `docs/product/BRAIN-BLUEPRINT.md` section 4. The load-bearing unknown before APP-017 is whether a deterministic palette pass degrades the model's geometry; settle it with a spike before designing the contract.
