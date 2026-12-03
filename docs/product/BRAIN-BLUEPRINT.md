# BRAIN BLUEPRINT — Vector Studio

**Cycle:** 2026-12-02 research cycle · **Mode:** research / architecture · **Subject:** `D:\000000 Lab\Unlimited Vector` (Vector Studio), reviewed against `docs/research/vector-art-competitive-research.pdf`

**Evidence labels:** `observed` (read or executed in this workspace), `derived` (mechanically computed from observed data), `inferred` (reasoning over observed facts), `unknown` (not established — with the reason given). Nothing in this document is a certification.

---

## 1. Outcome and NFR contract

Vector Studio's outcome is that a user hands over a raster image and receives **editable, safe, measurable vector geometry**, with the reconstruction model treated as a replaceable component rather than the product itself. The product succeeds when the artifact is trustworthy — not when the model produces plausible-looking SVG.

| Target | Value | Status |
|---|---|---|
| End-to-end latency | `unknown` — no measured p50/p95 across providers | Not established |
| Generation budget | ≤ 900 s wall clock, ≤ 12 takes | **observed** `backend/app/config.py:37-38` |
| Output size cap | 8 MB SVG, 30 000 elements, depth 60, 30 000 path commands | **observed** `backend/app/config.py:39-42` |
| Upload cap | 32 MB, 100 Mpx decoded | **observed** `backend/app/config.py:22-23` |
| Availability | single-user local process; no HA, no multi-tenant | **observed** `backend/app/main.py`, `docker-compose.yml` |
| RTO / RPO | `unknown` — SQLite + local files, no backup or restore path exists | Not established |
| Privacy | local-first; provider keys server-side only, never sent to the browser | **observed** `backend/app/engines/providers/base.py:75-88` |
| Accessibility | `unknown` — no audit of the shipped UI has been run | Not established |
| Localization | `unknown` — English strings only, no i18n layer | Not established |

**Acceptance criteria the product currently meets and should keep meeting** (from `docs/product/CONCEPT.md`, verified against code): no embedded raster in generated SVG; credentials never reach the browser; partial model output never breaks the preview; every generation is inspectable and exportable.

---

## 2. Brain statement

**Vector Studio has one Brain: the Vector Artifact Brain.** It owns the invariant that *every artifact the product publishes is safe, editable, vector-native and measurable* — and it owns the pipeline that produces it, from a normalized reference through model synthesis to a certified SVG document.

Everything else in the product adapts inward to that Brain. The provider adapters are a **port** it owns; the React studio is a **Tier 3 shell**; the image store is a **supporting bounded context** behind a narrow contract; the database is storage. When two subsystems disagree, the artifact contract wins, because the artifact is the only thing the user takes away.

The Brain currently has two engines:

- **Synthesis engine** (`backend/app/engines/generation.py`) — preprocessing, prompt construction, provider streaming, continuation, cancellation, persistence.
- **Assurance engine** (`backend/app/engines/svg_security.py`, `validation.py`, `optimization.py`, `exporting.py`) — sanitization, validation, repair, export profiles.

What it explicitly does **not** own: provider vendor specifics, storage engine choice, UI framework, model weights, and the user's source asset beyond a normalized reference.

**The central gap this cycle found:** the Assurance engine is a *sanitizer*, not an *assurer*. It removes what is unsafe but does not measure, guarantee or report what is good. The artifact leaves the pipeline as whatever text the model emitted, after removal of dangerous elements. There is no stage that can state how many colors the output actually uses, whether its node economy is reasonable, or whether it is truly vector-native beyond "no `<image>` survived". The competitive research in `docs/research/` independently converges on the same requirement, which is why this gap is a Brain-level one and not a feature request. **(Closed in the artifact-contract cycle: APP-017/018 `done-verified`.)**

---

## 3. Brain topology and ownership map

**Topology: single Brain, one supporting bounded context, one shell.**

| Element | Kind | Owns | Does not own |
|---|---|---|---|
| **Vector Artifact Brain** | Brain | Artifact invariants; synthesis pipeline; assurance pipeline; provider port; event contract | Source asset lifecycle; UI |
| **Reference Assets context** | Supporting bounded context (Tier 2) | Ingest validation, original bytes, normalization profiles, transform metadata, provenance | Model calls, artifact shape |
| **Studio shell** | Tier 3 shell | Layout, panes, editor gestures, notification surface | Domain rules, artifact guarantees |
| Provider adapters | Adapter (port implementation) | HTTP specifics, wire formats, vendor quirks | Artifact guarantees, capability semantics |

**Why not multiple Brains.** The two candidate co-equal contexts — reference intake and artifact production — share one direction of dependency and one artifact. Splitting them into independently owned Brains would create a distributed transaction over "normalized reference → artifact" with no consistency story, to solve a problem the current single-process design does not have. The reference context keeps its own state (image records, original bytes, transform metadata) and its own failure isolation (a corrupt file cannot abort a generation), which is the separation that actually matters.

**Why not a platform + product Brain split.** There is no shared platform capability that product Brains would consume. Provider access is a port of this one Brain, not a platform service.

**Command and event flow** (all **observed** in `backend/app/core/events.py`, `jobs.py`, `generation.py`):

```
POST /images            → ingest, store original, emit image.preprocessed
POST /generations       → queue job, persist queued
  job.started → model.connected → [generation.delta …]* → continuation.started? → validation.started
  → generation.completed | generation.failed | generation.cancelled
POST /svg/optimize      → deterministic transform of an existing artifact (manual only)
POST /export            → re-sanitize, profile, serialize
```

The event stream is the Brain's public surface: the shell, the replay recorder and the export path all consume the same ordered sequence with a persisted replay buffer (`backend/app/core/events.py`), so a reconnecting client resumes rather than restarts.

**Consistency model.** Strong consistency on a single generation row plus an append-only event log; the artifact is written only after validation returns a sanitized document. No cross-generation transactions exist and none are needed.

---

## 4. Weighted feature matrix

Scoring per the Brain skill: `EV` existential value ×7, `AG` architectural gravity ×6, `TR` technical/failure risk ×4, `CU` core uniqueness ×3 (range 20–100). Tiers: **T1** 80–100, **T2** 60–79, **T3** 35–59, **T4** 20–34.

| # | Feature / capability | EV | AG | TR | CU | Score | Tier | Confidence | Build strategy |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Streaming synthesis, continuation, cancellation, resume (`generation.py`, `core/events.py`) | 5 | 5 | 5 | 4 | **97** | T1 | High | Custom Core |
| 2 | Provider port + capability negotiation (`providers/base.py`, `registry.py`, `bootstrap.py`) | 5 | 5 | 4 | 4 | **93** | T1 | High | Custom Core |
| 3 | **Artifact assurance stage** — palette enforcement, true-vector check, geometry economy, artifact certificate | 5 | 5 | 4 | 4 | **93** | T1 | Medium | **Custom Core — not built** |
| 4 | SVG trust boundary — sanitize, validate, repair (`svg_security.py`, `validation.py`) | 4 | 5 | 5 | 3 | **87** | T1 | High | Custom Core |
| 5 | Reference ingest + normalization (`ingestion.py`, `preprocessing.py`) | 4 | 4 | 4 | 3 | **77** | T2 | High | Custom Core |
| 6 | Persistence, projects, revisions, checkpoints (`db/repository.py`) | 4 | 3 | 4 | 1 | **65** | T2 | High | Thin Adapter |
| 7 | Semantic layer tree + scene plan (`semantic.py`, `scene.py`) | 3 | 3 | 2 | 3 | **56** | T3 | Medium | Custom Core |
| 8 | Export profiles (`exporting.py`, `frontend/src/engines/export.ts`) | 4 | 2 | 3 | 1 | **55** | T3 | High | Thin Adapter |
| 9 | Observability — event log, usage metrics, replay (`core/events.py`, `fidelity.py`) | 3 | 3 | 3 | 1 | **54** | T3 | Medium | Custom Core |
| 10 | Editor operations (`frontend/src/store/editor.ts`) | 4 | 2 | 2 | 1 | **51** | T3 | High | Reuse Library |
| 11 | Batch, CLI, programmatic API | 3 | 2 | 3 | 1 | **48** | T3 | Medium | Defer |
| 12 | Fidelity metrics (`fidelity.py`) | 3 | 2 | 2 | 2 | **47** | T3 | Medium | Custom Core |
| 13 | Desktop shell, native dialogs, packaging (`frontend/electron/`) | 3 | 1 | 3 | 1 | **42** | T3 | High | Thin Adapter |
| 14 | Replay recording / WebM (`replay.py`, `export.ts`) | 2 | 2 | 2 | 2 | **40** | T3 | Medium | Defer |

**Quality overlays and overrides.** #4 is elevated by risk override: failure means untrusted SVG reaching a browser renderer, so its severity is independent of its gravity score. #3 carries a *positive* override from the competitive evidence — all five benchmarked competitors expose a color-count control, so the absence is table-stakes debt, not optional polish.

**Sensitivity check.** If #3's EV falls from 5 to 4 (a guarantee seen as refinement rather than survival), the score is 86; if its AG also falls to 4, the score is 80 — still Tier 1 at the boundary. The tier assignment is therefore robust to reasonable disagreement about its value. If #4's EV fell to 3, the score would be exactly 80; the risk override keeps it Tier 1 independently.

**Force-ranking.** Four Tier 1 rows exist but only one Brain. Rows 1–2 are the synthesis engine, rows 3–4 the assurance engine; they are capabilities inside one bounded context, not four brains. Rows 5–14 adapt inward.

**Distribution observation.** No row scores in Tier 4 — the product has no dead weight to cut, which is the expected outcome for a codebase this young, but it also means **the missing capability (row 3) is a gap, not an omission to be found elsewhere**.

---

## 5. Boundary and dependency map

```
                    ┌──────────────────────────────────────────────┐
  Tier 3 shell     │ React studio · CodeMirror · zustand · panes  │
                    └───────────────┬──────────────────────────────┘
                                    │ HTTP + SSE (events only)
                    ┌───────────────▼──────────────────────────────┐
  Tier 1 Brain     │ Vector Artifact Brain                        │
                    │  ┌────────────────────────────────────────┐  │
                    │  │ Synthesis engine                       │  │
                    │  │  prompts · stream · continuation       │  │
                    │  │  ┌──────────────┐   ┌───────────────┐  │  │
                    │  │  │ Provider     │   │ Assurance     │  │  │
                    │  │  │ PORT         │   │ engine        │  │  │
                    │  │  └──────┬───────┘   └───────────────┘  │  │
                    │  └─────────┼──────────────────────────────┘  │
                    └────────────┼──────────────────────────────┘
                                 │ port contract
              ┌──────────────────┼───────────────────┐
              ▼                  ▼                   ▼
        mock adapter     openai-compatible      native-svg
                    ┌──────────────────────────────┐
  Tier 2 context   │ Reference Assets             │  ingest · normalize · store
                    └──────────────────────────────┘
```

**Dependency direction.** The Brain owns the port (`GenerationRequest`, `Capabilities`, `BaseProvider.stream`) — **observed** `backend/app/engines/providers/base.py:28-90`. Adapters import the port and implement it; no adapter imports the shell, and no adapter may define artifact semantics. The shell imports only client-side types; the frontend never imports provider code (a rule stated in `docs/product/CONCEPT.md` and honoured by the current layout).

**Current leakage to remove.** `backend/app/engines/generation.py:119-136` reaches directly into the filesystem and calls `preprocess_image` inline, constructing an `IngestedImage` by hand from the stored record rather than through the Reference Assets contract. This duplicates knowledge of the ingest shape in the Brain and is the one place where the supporting context's boundary is already soft. A `reference_for_generation(image_id) -> NormalizedReference` port would make the seam explicit and testable.

**Enforcement.** No architecture test currently forbids forbidden imports. The cheapest effective fitness function is a test that fails if `backend/app/engines/providers/` imports from `backend/app/engines/` outside the port module, and one that fails if `frontend/src/` imports anything under a provider path.

---

## 6. Invariants and state model

### 6.1 Invariants owned by the Brain

| ID | Invariant | Enforcement point | Status |
|---|---|---|---|
| INV-1 | No untrusted SVG ever leaves the backend | `svg_security.sanitize_svg` before persist and again before export | **observed** `svg_security.py:228`, `exporting.py:13-15` |
| INV-2 | A generation publishes an artifact only after validation | `generation.py:371-401` | **observed** |
| INV-3 | Provider credentials never reach the browser | key resolved server-side from env; API output masks it | **observed** `providers/base.py:75-88`, `config.mask_secret` |
| INV-4 | Provider endpoints must be https and non-private unless explicitly allowed | `validate_provider_url` | **observed** `providers/base.py:91-140` |
| INV-5 | Partial model output never corrupts the canonical buffer | continuation merges via `safe_merge`; the preview sanitizer works on a copy | **observed** `generation.py:261-269` |
| INV-6 | Every SVG element carries a stable id so the editor and layer tree agree | `canonicalize_ids` + `ensureStableIds` | **observed** `svg_security.py:193-208` |
| INV-7 | Decoded images are bounded (bytes, pixels, depth) | ingest limits | **observed** `ingestion.py:54-82` |
| **INV-8** | **The published artifact declares its measurable properties: actual color count, node and path economy, true-vector status, fidelity against the reference** | `assurance.assure` + `artifact.measure`; certificate on generation rows and export | **Observed — APP-017/018 `done-verified` in `ROADMAP.md`** |

INV-8 is the invariant the competitive research independently converges on ("validate the actual visible palette after geometry optimization and export; expose the actual output color count rather than only the requested value"). It is the single addition that converts Vector Studio from *a viewer for model output* into *a studio that certifies vector artifacts*.

### 6.2 State model

```
Project ──1:N── Image ──1:N── Generation ──1:N── Event
                        │            │            │
                     transform    revisions   checkpoints
                    metadata    (svg, raw)   (sanitized
                                  │            preview)
                                  ▼
                              Artifact  (the Brain's output;
                                          no separate store — it is
                                          the validated SVG text)
```

**Legal states.** `queued → generating → validating → completed | incomplete | failed | cancelled` (**observed** `generation.py:384-401`, `frontend/src/types.ts:141-153`). `resume` creates a *new* generation seeded from the previous raw output rather than mutating history (`api/v1.py:320-348`) — a sound choice, because it preserves the audit trail of failed attempts.

**Illegal states the code prevents.** Publishing an unsanitized artifact (INV-1); publishing a partially parsed document (INV-2); a generation referencing a deleted provider or image (`generation.py:91-98`).

**Concurrency.** One job per generation id; a cancellation event polled every 500 ms without cancelling the provider read task (`generation.py:28-68`). The event broker buffers a bounded number of events so a slow subscriber cannot block the producer.

---

## 7. Threat model and trust boundaries

**Assets:** user images (private, possibly sensitive), provider API keys, generated artifacts, the local SQLite database, the exported files.

| Boundary | Untrusted input | Controls | Status |
|---|---|---|---|
| Upload → Reference Assets | arbitrary bytes | magic-byte validation, size/pixel caps, EXIF transpose, original bytes kept unmodified | **observed** `ingestion.py` |
| Model → Artifact | model text | element allow-list, attribute behavioral checks, URL/scheme rejection, numeric sanity, depth/size caps, DTD/entity ban, id canonicalization | **observed** `svg_security.py` |
| Artifact → Browser | sanitized SVG | preview sanitizer (client), `data:` image isolation, CSP `img-src 'self' data: blob:`, Electron `sandbox` + `contextIsolation` | **observed** |
| Artifact → Export | edited SVG | re-sanitization before every export | **observed** `exporting.py:12-15` |
| Browser → Backend | request payloads | typed schemas, structured errors | **observed** `api/v1.py`, `models/schemas.py` |
| Backend → Provider | outbound URL | https enforcement, private/loopback/CGNAT rejection, credential redaction | **observed** `providers/base.py` |

**Two findings from this cycle, both static-analysis observations (`derived`):**

1. **The server's attribute allow-list is dead code.** `ALLOWED_ATTRIBUTES` is defined at `backend/app/engines/svg_security.py:35` and never referenced again — the only allow-list applied on the server is `ALLOWED_ELEMENTS` (`svg_security.py:285`). Attributes are instead judged by the behavioral checks in `_validate_attribute` (`svg_security.py:135-174`), which do block the dangerous classes (`on*` handlers, non-fragment `href`, `javascript:`/`data:` URLs, malformed path data, non-finite numbers). So this is **not an exploitable hole**; it is a false contract. The module docstring says the client uses "a matching allow-list", and it does not match: the client removes any attribute outside its list (`frontend/src/engines/incrementalSvg.ts:183`), while the server keeps unknown-but-harmless attributes. **Consequence:** the preview is not a faithful representation of the exported file — the user sees attributes stripped that the exported SVG still contains. The fix is to apply the server allow-list, which makes preview and export agree and turns the dead constant into a live guarantee.

2. **No defence in depth against a hostile provider.** A provider that returns an SVG containing, say, a `<pattern>` whose `href` resolves internally to a `<use>` chain is handled, but the sanitizer has no notion of *quota* on generated geometry beyond fixed caps, and no notion of provenance for the artifact beyond the raw text. Reasonable for a local-first tool; it should be stated as an accepted risk rather than assumed safe.

**Not established.** No penetration test, no dependency audit output, and no ASVS-aligned review exist for this codebase — `unknown`, not "clean".

---

## 8. Data lifecycle

| Data | Where | Retention | Classification | Notes |
|---|---|---|---|---|
| Original image bytes | `<userData>/data/images/<id>/original.<ext>` | Until project deletion | User-private | Never modified; the authoritative source |
| Processed reference | `<userData>/data/images/<id>/processed.png` | Same | User-private | Derived; regenerable |
| Transform metadata | SQLite `images.transform` | Same | Internal | Scale, offsets, alpha handling |
| Provider credentials | `backend/.env` or provider `api_key_env` | Until rotated | **Secret** | Env-referenced by default; never returned raw |
| Raw model output | SQLite `generations.raw_output` | Until deletion | Untrusted | Retained for debugging; treated as hostile |
| Sanitized artifact | SQLite `generations.svg` + revisions | Until deletion | Product output | The published document |
| Events | SQLite `generations` events table | Until deletion | Operational | Replay source of truth |

**Missing lifecycle controls (all `unknown`/absent):** no export of a project as a self-contained bundle with provenance, no deletion cascade from project → images → generations (the repository exposes `delete_project`, but whether it removes image files on disk is **unverified**), no retention policy, no encryption at rest, no backup or restore path.

---

## 9. Contract map

| Contract | Shape | Versioning | Compatibility | Notes |
|---|---|---|---|---|
| Provider port (in-process) | `GenerationRequest` dataclass, `BaseProvider.stream` → `GenerationChunk` | implicit | adding an optional field is safe; changing `stream` is not | **observed** `providers/base.py` |
| Capabilities | Pydantic `Capabilities` (17 fields) | implicit | model-dump merged over provider defaults | **observed** `schemas.py:14-30` |
| REST API | `/api/v1/*`, JSON | URL prefix only | unknown | `docs/api.md` documents the routes |
| Event stream | SSE, `Event.to_sse()` / `Event.from_wire()` | wire-shape coupled | persisted replay must parse both shapes — a real bug class, already fixed once | **observed** `core/events.py`, `PROGRESS.md` |
| Settings | `GenerationSettings` (19 fields) | implicit | stored as JSON per generation; unknown fields ignored | **observed** `schemas.py:154-180` |
| **Artifact** | SVG text | **none** | **none** | **The missing contract.** Nothing declares what a valid artifact must satisfy |

**Missing: an artifact contract.** A versioned, machine-readable description of what the product guarantees about a published SVG — true-vector status, palette size and actual count, node/path economy, gradient and transparency usage, reference fidelity — would let the shell, the export path and any future API consumer rely on the same promises, and it is exactly the shape a "guarantee instead of a request" differentiation requires.

**Idempotency and ordering.** Generation creation is idempotent in effect (each call creates a new generation row); events are strictly ordered per generation by sequence number with a persisted replay buffer. There is no idempotency key on `POST /images` or `POST /generations` — a retried request duplicates work. Accepted for a single-user local tool; worth recording.

---

## 10. Test and verification strategy

**Observed baseline (this session):** backend `pytest` → **32 passed**; frontend `vitest` → **19 passed** (9 of them added this session for the image-input pipeline); `npm run lint` (tsc) → clean; `npm run build` → success. A live end-to-end run against the xKiro provider produced validated SVG from three real vision models (`PROGRESS.md`).

| Tier | Needs | Current state |
|---|---|---|
| T1 Brain | unit, contract, failure-injection, concurrency, fuzz on the sanitizer | Sanitizer has dedicated tests (`backend/tests/test_svg_security.py`); **no fuzz or property test** over SVG inputs |
| T1 Brain | **artifact property tests** — palette count, node economy, true-vector | Present (`backend/tests/test_artifact.py`, `test_palette.py`, `test_assurance.py`); APP-017/018 `done-verified` |
| T1 Brain | provider-adapter contract tests against a shared harness | Adapter tests exist; a shared contract harness does not |
| T2 Reference Assets | ingest edge cases, decompression bombs, EXIF, alpha | Present (`backend/tests/test_ingestion_preprocessing.py`) |
| T2 Persistence | migration and cascade tests | **Unverified** |
| T3 shell | workflow, accessibility, visual | Accessibility **not audited** |
| Desktop | IPC, native dialogs, packaged artifact | Exercised this session: upload through the native dialog, drag-and-drop and paste all verified in the packaged build |
| Observability | redaction check on events and provider errors | Partial — provider detail is truncated, not proven redacted |

**Determinism.** The mock provider gives a deterministic path; the live providers do not, and the recorded replay buffer makes a run reproducible after the fact.

---

## 11. Observability plan

**Observed today.** An append-only event log per generation with typed events (`job.started`, `model.connected`, `generation.delta`, `generation.checkpoint`, `validation.started`, `validation.warning`, `generation.completed/failed/cancelled`), persisted and replayable; usage and elapsed-time metrics on the event stream; provider errors surfaced with truncated detail.

**Gaps that matter for an AI product:** no correlation id that ties a request, a provider call, a model id and an artifact together beyond the generation id; no record of *which* provider/model produced a given artifact in the artifact itself; no cost accounting (tokens are counted, but not money); no alert surface (there is nothing to alert on, because nothing is watched).

**Proposed minimum for the artifact certificate:** each published artifact carries the provider id, model id, request settings digest, generation id, and the measured properties — so an exported SVG can be traced back to the run that produced it.

---

## 12. ADR and fitness-function register

Existing ADRs: `docs/product/decisions/ADR-001.md`, `ADR-002.md`.

| ID | Decision | Alternatives rejected | Revisit trigger |
|---|---|---|---|
| ADR-001 (existing) | Provider abstraction behind one port | Direct vendor SDK calls | A provider needs a capability the port cannot express |
| ADR-002 (existing) | Native SVG document format, stable ids | Raster-only outputs, JSON graph | Layer editing cannot address nodes |
| **ADR-003 (accepted)** | **The Brain publishes artifacts with declared properties; assurance runs inside the generation path** | (a) assurance as an optional post-hoc tool the user runs; (b) prompt-only guidance to the model; (c) a separate microservice | The assurance stage cannot meet latency, or the model proves able to honour the contract directly |
| **ADR-004 (accepted)** | **Color count is enforced deterministically on the artifact, not requested from the model** | (a) prompt-level "use N colors"; (b) trusting the model | The model's palette adherence proves reliable across providers |
| **ADR-005 (accepted)** | **The server allow-list becomes authoritative; the client mirrors it** | Keep the current asymmetric behaviour | The two sanitizers diverge further |
| **ADR-006 (proposed)** | Reference Assets is reached through a port, not by inline file access | Inline access (current) | A second reference source (URL, scanner, API) appears |

**Fitness functions to implement as CI checks:** no provider adapter imports outside the port module; the artifact contract's required fields are present on every published artifact; the sanitizer's output is a fixed point (sanitizing twice changes nothing); the client's sanitizer output is a subset of the server's.

---

## 13. Assumptions and open risks

| # | Assumption / risk | Label | Mitigation | Owner |
|---|---|---|---|---|
| A1 | The artifact certificate is the highest-value addition rather than more editor features | `inferred` from competitor parity + PDF core requirement | Validate with 3 users before building the full certificate | product |
| A2 | Enforcing a palette post-generation does not destroy the model's geometry quality | `unknown` — no experiment run | Spike: take 20 existing artifacts, quantize to N, measure node delta and visual delta | engineering |
| A3 | Users want *guarantees* over *requests* for color count | `inferred` from all five competitors exposing it as a request | The certificate surfaces the request, the actual count, and any divergence | product |
| A4 | The PDF's inventory is a requirements catalogue, not an architecture to copy | `derived` — its Phase 01 describes a classical tracer; this product is model-in-the-loop | Do not build a Bézier-fitting engine; borrow requirements only | engineering |
| A5 | The 22 "Essential" items in the PDF are genuinely essential for this market | `inferred` — the document itself labels classifications as planning judgments | Treat as a checklist, not a spec | product |
| R1 | No backup/restore for local projects | `observed` absent | Add an export-project bundle before any release | engineering |
| R2 | No accessibility audit of the shipped UI | `unknown` | WCAG 2.2 AA pass before a public release | design |
| R3 | Artifact deletion may orphan image files on disk | `unknown` — cascade not verified | Verify and fix the deletion path | engineering |
| R4 | Third-party dependency risk unassessed | `unknown` — no audit output exists | Dependency audit + secret scan in CI | engineering |
| R5 | The generated SVG's legal provenance for trained models is unexamined | `unknown` | Out of scope for engineering; a product/editorial decision | product |

**What would invalidate this blueprint.** If the artifact certificate proves not to be what users value, row 3 collapses and the Brain reverts to a single-engine synthesis product with the assurance engine kept purely as a safety control — in which case the editor shell (row 10) and fidelity metrics (row 12) should be promoted, because they would be carrying the user-visible value alone.
