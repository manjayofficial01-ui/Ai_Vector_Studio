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

## Status key
proposed → in-progress → done-verified / done-unverified / blocked / rejected. Source of truth for this run.

`done-unverified` means the code exists but could not be exercised in this session (no Docker daemon, no browser automation, no live model endpoint). See `docs/limitations.md`.
