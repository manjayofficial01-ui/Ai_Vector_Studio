# ROADMAP — Vector Studio

| ID | Title | Type | Priority | Value | Effort | Confidence | Status | Acceptance criteria | Verification |
|---|---|---|---|---|---|---|---|---|---|
| APP-001 | Backend foundation: config, schemas, SQLite, ingestion, preprocessing | Core | P0 | High | M | High | proposed | Signature validation, EXIF, 2048 pad, metadata | pytest |
| APP-002 | Provider adapters + mock + OpenAI-compatible + SSE | Core | P0 | High | L | High | proposed | Real stream deltas, capabilities, mock labeled | pytest + integration |
| APP-003 | SVG security, validation, repair, semantic parse, optimize | Core | P0 | High | L | High | proposed | Unsafe SVG rejected; valid SVG parsed | pytest |
| APP-004 | API routes + structured errors | Core | P1 | High | M | High | proposed | All documented endpoints respond | pytest + curl |
| APP-005 | Frontend scaffold, tokens, light/dark, app shell | Core | P1 | High | M | High | proposed | Build passes; tokens centralized | npm run build |
| APP-006 | Upload + settings + SSE client + store | Core | P1 | High | M | High | proposed | Stream reaches store | build + manual |
| APP-007 | Safe incremental preview + code editor sync | Core | P1 | High | L | Medium | proposed | Partial XML never breaks preview | vitest + manual |
| APP-008 | Layers, properties, compare, replay, export | Core | P1 | Medium | L | Medium | proposed | Editing updates source; replay scrub | vitest + manual |
| APP-009 | Fidelity metrics + scene plan + refinement hooks | Advanced | P2 | Medium | M | Medium | proposed | Metrics shown, not overclaimed | pytest |
| APP-010 | Docker, env, installation/API/model docs | Release | P1 | High | M | High | proposed | compose config valid | docker compose config |
| APP-011 | Unit/integration/e2e tests + hardening | Release | P1 | High | L | Medium | proposed | Suites pass; no P0 open | pytest + vitest |
| APP-012 | Independent review + final report | Release | P2 | Medium | S | High | proposed | Diff reviewed; buckets recorded | report |

## Status key
proposed → in-progress → done-verified / done-unverified / blocked / rejected. Source of truth for this run.
