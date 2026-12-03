# Brain Blueprint — Parametric Human Head Engine

**Status:** S1 implemented and verified on 2026-12-03 (APP-026…028); ranks 4–8 remain proposed. **Date:** 2026-12-03. **Owner:** unassigned.
**Source specification:** `C:/Users/Manjay Dangol/OneDrive/Desktop/drawing head.html` (print-ready technical report; referred to below as `SPEC`).
**Method:** `brain-of-application-by-manjay`, phases 0–3. No implementation code is authorised by this document.

Evidence labels: `observed` — read from repository files in this session; `documented` — asserted by SPEC or existing docs but not independently verified; `inferred` — architectural judgement; `unknown` — no evidence yet.

---

## 1. Outcome contract, constraints, risk (Phase 0)

**Users / jobs to be done.** An illustrator who needs (a) construction guides that follow real projection rather than a flat stencil, (b) a repeatable, editable vector head from explicit parameters, and (c) a way to check where their own drawing violates the canonical proportions. `documented` (SPEC §5.1, Modes A–C). No user interview, ticket, or usage data exists in this repository: `observed`/`unknown`.

**Proposed outcomes and acceptance criteria** (all `proposed`, none measured):

| Outcome | Acceptance criterion | Status |
|---|---|---|
| Deterministic head geometry | Same `HeadRigV1` + camera + pose produces byte-identical SVG and landmark table across runs and machines | NOT RUN |
| Truthful artifact | Every generated SVG passes `sanitize_svg` → `validate_svg` → `assure` and its certificate reports measured (not requested) properties | NOT RUN |
| Proportion integrity | Eye line, fifths, thirds and declared plumb locks hold within the tolerances in the rig; φ overlay is opt-in and never silently moves a landmark | NOT RUN |
| Reversible evaluation | Guides are a non-destructive layer; rendering does not write to the DB or mutate user artwork | NOT RUN |

**Non-goals.** No tracing/Bézier fitting of user raster art, no pen/handle authoring workspace, no raster adjustment sliders, no face recognition or inference of age/sex/ancestry from images. The first three are already explicitly excluded in `docs/product/ROADMAP.md:39`; the fourth is a new boundary this blueprint adds. The parametric engine generates new geometry; it does not implement the excluded tracing features.

**System profile.** `observed`: single FastAPI process (`backend/app/api/v1.py:47`), React/Vite zustand shell, Electron packaging, SQLite, no distributed queue. `documented`: SPEC proposes pure TS or Rust/WASM kernel, 60 FPS interactive mannequin, JSON Schema `ParametricHeadRig v1.0`. `unknown`: deployment budget, supported locale set, operating handoff for a new editor mode.

**Quality targets.** Latency/throughput/capacity/availability/RTO/RPO: `unknown` for this feature. Provisional SLO to validate, not a promise: static SVG render p95 < 50 ms for ≤ 64 facets on the documented target desktop; Mode D frame budget 16.7 ms explicitly out of scope for v1. Accessibility: new controls must meet the same keyboard/label standard as the existing shell (`observed`: `docs/product/VALIDATION.md`).

**Risk tier: elevated (not regulated).** Triggers: anthropometric and sex-dimorphism parameters (bias/misuse), untrusted rig JSON (resource exhaustion), user-supplied drawing in the future critique mode (privacy). No payment, safety-critical action, or multi-tenant access. `inferred`.

**Decision boundary requiring human approval.** Shipping numeric Farkas anthropometric ranges or Marquardt-derived geometry (attribution/licensing and "not medical/identity inference" wording); promoting φ overlays beyond an aesthetic preset; persisting or uploading user drawings; enabling Mode D with real-time capture; changing the existing artifact certificate schema.

---

## 2. Research and topology decision (Phase 1)

**Repository findings** (`observed`):

- One existing Brain — **Vector Artifact Brain** — owns synthesis + assurance, the provider port and the certificate (`docs/product/BRAIN-BLUEPRINT.md:29-59`; INV-1…INV-8 at `:146-159`). The blueprint text still marks INV-8 as "absent" while `ROADMAP.md:29-36` marks APP-017/018 as `done-verified`: **documentation drift**, not a code gap.
- Deterministic SVG transforms already exist without a provider or generation row: `/svg/optimize`, `/svg/scene`, `/svg/layers` (`backend/app/api/v1.py:384-415`). This is the correct seam for a new generator; the provider registry is not.
- Assurance is an ordered pure pipeline (`backend/app/engines/assurance.py:66-155`); measurement and certificate live in `artifact.py:432-509`; sanitizer authority in `svg_security.py:252`. Reusing them keeps one source of truth for "what is publishable".
- NumPy appears only in `fidelity.py:14-80`. There is no 3D transform, quaternion, projection, spline or facet code to reuse. All head math is net-new. `observed`.
- Documented test baseline: backend **81**, frontend **33** (`README.md:165-166`, `PROGRESS.md:181`); suites not run during this blueprint. `observed` (documented counts).

**Specification findings** (`documented`, from SPEC):

- Four stacked layers: 3D primitive scaffold, canonical proportion grid, surface splines/facets, morph/deformation rig (SPEC §Executive Architecture).
- Four modes: A guides/snapping, B parametric SVG generator, C proportion analyzer, D live 3D-to-2D mannequin at 60 FPS (SPEC §5.1).
- `ParametricHeadRig v1.0` schema: camera, pose (Euler **and** quaternion — two representations of one state), Loomis constants, proportion presets, demographic morphs, FACS AUs, 19+ landmarks, spline chains, plumb locks, φ overlay (SPEC §5.2).
- SPEC explicitly rejects φ as a universal rule: empirical ratios contradict most φ claims, and it recommends an optional "Harmonic Caliper / Aesthetic Overlay" with bias caveats (SPEC §2.4). This is a useful, self-limiting design decision.
- No measured performance results, no user research, and no test suite accompany the SPEC. `observed`.

**Topology decision: multiple Brains, one-way dependency.**

| Element | Kind | Owns | Does not own |
|---|---|---|---|
| **Head Geometry Brain** (new, Tier 1) | Brain | Canonical landmark registry, proportion laws, Loomis scaffold, projection, splines, morph deltas, rig schema, guide/critique rules, deterministic render | Sanitisation, certificate, storage, transport, UI, provider calls |
| **Vector Artifact Brain** (existing, Tier 1) | Brain | Artifact invariants, assurance pipeline, certificate, export profiles, provider port | Head geometry, canonical proportions, pose math |
| Studio shell | Tier 3 shell | Parametric panel, preview, controls, accessibility states | Domain rules, geometry, certificate semantics |
| Artifact sink | Outbound port implemented by existing assurance engines | `render → sanitize → validate → assure → measure` | Head geometry |

**Why not one Brain.** The existing Brain's invariant is "every published artifact is safe, vector-native and measurable"; the new Brain's invariant is "a canonical head is geometrically coherent and reproducible". They have different state (artifact rows vs. rig config), different failure modes (unsafe markup vs. degenerate projection), and different change cadence (security policy vs. artistic constants). Folding geometry into the Artifact Brain would make the security pipeline own anthropometric constants.

**Why not a Brain network.** There is one one-way handoff: `HeadRigV1 → SVG → assurance`. No bidirectional commands, no durable event log, no compensation path, no cross-process transaction. A network would add failure boundaries the single-process app does not need — the same reasoning recorded in `BRAIN-BLUEPRINT.md:57`, now applied to a genuinely separate invariant set.

**Diagnostic tests.** Existential failure: if the rig is wrong, every mode (A–D) is wrong → Brain. Dependency gravity: every spline, guide and critique references the landmark table → Brain. Adaptation direction: when a stylisation slider conflicts with a plumb lock, the canonical law wins unless the user explicitly relaxes it → Brain-owned rule. Scope: trackball rendering and panels are shell; projection math is domain. Harm: demographic parameters and untrusted rig JSON raise consequence above their visual scope → risk override.

---

## 3. Weighted feature matrix (Phase 2)

`Score = EV×7 + AG×6 + TR×4 + CU×3` (range 20–100). EV existential value, AG architectural gravity, TR technical/failure risk, CU core uniqueness. Confidence is about the *estimate*, not the score arithmetic. Overlays: S security, P privacy, A safety/authorization, C compliance, R reliability/recovery, X accessibility, O operability/cost — `low | medium | high | unknown`.

| Rank | Feature | EV/AG/TR/CU | Score | Tier | Overlays (S/P/A/C/R/X/O) | Confidence / rationale | Strategy | Owner | Re-score trigger |
|---|---|---|---|---|---|---|---|---|---|
| 0 | Artifact assurance + certificate (existing) | 5/5/5/4 | **97** | 1 (existing, done-verified) | high/low/low/low/high/medium/medium | high — `ROADMAP.md:29-36` evidence | Reuse as-is | existing | Certificate schema change |
| 1 | Head Geometry Brain: canonical rig, projection, splines, render contract | 5/5/4/5 | **96** | **1** | medium/low/medium/medium/medium/medium/medium | medium — SPEC is detailed but unimplemented | Custom Core | unassigned | Any mode ships; empirical validation fails |
| 2 | Morph parameter surface (age, sex, anthropometry, FACS, style) | 4/4/3/4 | **76** | 2 | medium/medium/high/medium/medium/medium/medium | medium — SPEC §4; same rig state as rank 1 | Custom Core (inside Brain) | unassigned | objection to demographic controls |
| 3 | Proportion analyzer / critique (Mode C) | 4/4/2/4 | **72** | 2 | low/medium/low/low/low/medium/low | medium — SPEC §5.1; reuses canonical invariants | Custom Core (read-only) | unassigned | user evidence that critique is the primary job → re-score EV to 5 (score 80, Tier 1) |
| 4 | Guide overlay + magnetic snapping (Mode A) | 4/3/3/4 | **70** | 2 | low/low/low/low/medium/high/medium | medium — SPEC §5.1; shell-sensitive | Thin Adapter (SVG layer) | unassigned | editor integration proves AG ≥ 4 (score 76) |
| 5 | Asaro facet shading (42–64 planar facets) | 3/3/3/4 | **63** | 2 | medium/low/low/low/medium/low/medium | low-to-medium — SPEC §3.4; boolean union cost unmeasured | Custom Core (deferred) | unassigned | rendering budget measured |
| 6 | Rig preset persistence / versioned library | 3/3/4/2 | **61** | 2 | low/low/low/low/high/low/medium | low — no user demand evidence | Defer | unassigned | users request saved rigs |
| 7 | Live poseable mannequin, 60 FPS (Mode D) | 2/2/4/3 | **51** | 3 | medium/low/low/low/high/medium/high | medium — SPEC §5.1; high cost, weak proximity to artifact output | Defer | unassigned | kernel p95 measured; explicit user demand |
| 8 | φ / decagon aesthetic calipers | 2/1/2/2 | **34** | 4 | low/low/high/high/low/low/low | high that it is optional — SPEC §2.4 verdict | Defer, default off | unassigned | licensed/attributed dataset resolved |
| — | Infer age/sex/ancestry from a user photo | 1/1/5/1 | 36 | — | medium/**high**/**high**/high/low/**high**/low | **Rejected by risk override**: privacy + authorization + misuse; not in SPEC as an engine behaviour | Reject | — | explicit policy change by owner |

**Sensitivity check.** Rank 1 stays Tier 1 under every plausible re-score (even EV=4, AG=4 → 83). Rank 3 is nearest a boundary: one EV point makes it Tier 1. Rank 5 and 6 are close enough that a measured rendering budget or a saved-rig request changes their order, not the build gate. `inferred`.

**80/20 allocation.** ~50% of a first cycle on rank 1 (kernel + invariants + tests), ~30% on rank 0 integration (port, certificate), ~20% on the smallest shell that can render a rig; ranks 2–8 only after the gate in §11 passes.

---

## 4. Boundary and dependency map (Phase 3.5)

```text
frontend shell (Tier 3)
  api.head.render(rig) ──HTTP──▶ POST /api/v1/head/render
                                      │
                          Head Geometry Brain (pure)
                          rig.py · geometry.py · projection.py
                          splines.py · morphs.py · svg.py · guides.py
                                      │  HeadRender{svg, landmarks2d, digest}
                                      ▼
                          ArtifactSink port
                          sanitize_svg → validate_svg → assure → measure
                                      │
                          existing Vector Artifact Brain
```

**Allowed dependency direction:** shell → API → Head Geometry Brain → (return value) → Artifact Brain. The Brain imports only stdlib math, JSON and its own typed models; no FastAPI, SQLAlchemy, aiosqlite, PIL, DOM, `requests`, clock or randomness. `proposed`; enforce with an AST import test in `backend/tests/test_architecture.py` (fitness function FF-1).

**Why the kernel is Python, not TypeScript/Rust-WASM (deviation from SPEC Phase 1).** `observed`: the artifact Brain, sanitizer, certificate and export are Python; the frontend is a shell. `inferred`: a second math implementation in TS would duplicate canonical constants and break the byte-identical determinism invariant, and WASM/FFI adds a build toolchain the repo does not have. One Python kernel is the lower-risk path to a truthful artifact. **Revisit trigger:** Mode D is funded and a measured p95 exceeds budget — then compile the same kernel to WASM rather than porting it. Record as ADR-010.

**Client mirror rule.** The rig JSON schema is shared: backend publishes a JSON Schema; frontend derives its TypeScript types from it (or a checked-in generated file with a CI diff check, FF-2). Numeric constants must have exactly one source — the backend canonical registry — so UI presets cannot drift.

---

## 5. Invariants and state model (Phase 3.6)

| ID | Invariant | Enforcement | Verification |
|---|---|---|---|
| HG-1 | A versioned rig (`schemaVersion`, `rigId`) plus camera plus pose yields byte-identical SVG and landmark output | canonical JSON → sha256 cache key; sorted serialization; no clock/random | determinism property test (FF-3) |
| HG-2 | Every spline/chain/plumb-lock references a declared landmark id | pydantic validator + registry lookup | invalid-id test |
| HG-3 | Canonical laws hold: eye line at 0.5H; five eye-width modules; thirds; declared plumb locks within tolerance | canonical constants + `measureProportions` | invariant test on presets and fuzzed poses |
| HG-4 | φ overlay is off by default, aesthetic-only, and cannot alter canonical landmarks | separate guide layer; flag in rig | negative test: overlay on/off → base SVG unchanged |
| HG-5 | Morph weights are bounded; all outputs finite; jaw hinge angle finite | Field constraints + `math.isfinite` at render boundary | fuzz test (NaN/Inf/huge weights) |
| HG-6 | Projection has no singularity: `D_cam − Z_c ≥ ε`; orthographic mode is explicit | clamp/reject before division | boundary tests at `Z_c ≈ D_cam` |
| HG-7 | Centripetal Catmull–Rom → cubic Bézier conversion is C1 and cusp-free for distinct consecutive points; tension in declared range | spline module | geometric continuity test |
| HG-8 | Generated SVG passes sanitizer and validator unchanged (fixed point) and receives a certificate from the Artifact Brain | ArtifactSink pipeline | pipeline property test (FF-4) |
| HG-9 | Guide geometry is non-destructive: it never enters the published artifact unless explicitly baked via a separate endpoint | separate `<g id="guide-layer">`, excluded by export profile | export comparison test |
| HG-10 | Demographic inputs are explicit stylisation parameters; no inference from user content, no identity claims in metadata | schema wording + provenance allow-list | code review + metadata test |
| HG-11 | Head Geometry Brain has no side effects: no DB, file, network, clock or randomness | import-boundary test | FF-1 |

**State model.** `HeadRigV1` (request-scoped value object) → derived 3D landmarks → pose rotation → projected 2D landmarks → spline/facet geometry → SVG string → certified artifact. No mutable canonical state; no persisted rig in v1; derived values are recomputed or cached by digest. `Project → Image → Generation → Event` remains the Artifact Brain's state (`BRAIN-BLUEPRINT.md:161-164`) and is untouched by this feature.

**Illegal states** to reject: Euler and quaternion pose both set but inconsistent (normalise to one authoritative field — Euler in, quaternion derived); `D_cam ≤ max Z_c`; unknown landmark id in a chain; tension outside declared range; facet count > 64; viewport beyond agreed cap; duplicate landmark ids.

---

## 6. Threat model and trust boundaries (Phase 3.7)

| Asset | Actor / entry point | Threat | Mitigation | Acceptance |
|---|---|---|---|---|
| Rig JSON | Studio user via `POST /head/render` | Oversized arrays, NaN/Inf, path-like fields, unknown ids | pydantic bounds, finite checks, closed enum of ids, body size cap, depth cap | fuzz corpus rejected with typed 422, no 500 |
| Generated SVG | Head Geometry Brain output | Script/event handlers, external refs, namespace tricks | existing `sanitize_svg` allow-list + validator before publish; fixed point | FF-4 and existing `test_svg_security.py` |
| Compute budget | Any caller | 64 facets × deep spline chains × large viewport → CPU exhaustion | caps on facets/chains/viewport, request timeout, no server-side 60 FPS loop in v1 | load test with cap boundaries |
| Demographic parameters | Studio user | Misuse as identity/geographic inference; stereotyping | explicit "stylisation only" wording, no photo inference, no demographic values in export metadata beyond digest | metadata test + copy review |
| φ overlay | Studio user | Physiognomy claims from an empirically weak rule | off by default, labelled aesthetic caliper, SPEC §2.4 caveat carried into UI text | UI copy test/review |
| User drawing (Mode C, later) | Studio user | Private image leaves device or is retained | no persistence in v1; if added, reuse image-ingest retention and consent rules | privacy review before enabling |
| Secrets | n/a | API key leakage through new endpoint | new path never touches provider registry or config secrets | API test asserts no key in response |

No LLM is in this path, so prompt-injection controls are `N/A`. `observed` (repository) + `inferred` (design).

---

## 7. Data lifecycle (Phase 3.8)

- **Classification:** rig config = user-provided stylisation preferences (low sensitivity, but treat demographic fields carefully); generated SVG = user artifact; critique input (future) = user content.
- **Minimisation:** no IP, device id, or account data in v1. Export metadata uses the existing allow-listed provenance fields (`generator`, `generationId`, `settingsDigest`) — never raw demographic values.
- **Collection/retention/deletion:** none for rig config in v1 (request-scoped, in memory, discarded). Artifacts follow the existing generation lifecycle if the user saves them. No new DB migration.
- **Lineage:** rig digest + schema version in provenance; renderer version pinned with the rig version.
- **Backup/restore/tenant isolation/redaction:** not applicable in v1; revisit if presets are persisted. `unknown` owner for a future retention policy.
- **Licensing:** attribution requirements for Farkas-derived numeric ranges and Marquardt geometry are `unknown` — human review required before shipping those values (decision boundary §1).

---

## 8. Contract map (Phase 3.9)

| Contract | Owner | Shape | Compatibility |
|---|---|---|---|
| `HeadRigV1` | Head Geometry Brain | JSON Schema 2020-12 from SPEC §5.2, pydantic model on server, generated TS types on client | additive-only within `1.x`; unknown fields rejected; `schemaVersion` required |
| `HeadRender` | Head Geometry Brain | `{ svg, landmarks2d[], digest, geometryReport }` | additive fields only; digest covers canonical rig + camera + pose |
| `ProportionReport` | Head Geometry Brain | declared locks, measured deviation, pass/fail per lock | stable ids from landmark registry |
| `ArtifactSink` | Vector Artifact Brain | accepts SVG + generation settings + provenance, returns certificate | existing assurance contract, unchanged |
| Errors | Head Geometry Brain | typed taxonomy: `invalid-rig`, `unknown-landmark`, `degenerate-projection`, `budget-exceeded` | HTTP 422 for validation, 400 for degenerate geometry; no stack traces |

**Idempotency/ordering:** render is a pure function — replaying a request is safe; no dedup store needed. Delivery semantics: synchronous request/response in v1. Migration: none; future persisted rigs need a version field and expand/contract before schema changes.

---

## 9. Test and verification strategy (Phase 3.10)

| Layer | Tests | Gate for first slice | Status |
|---|---|---|---|
| Pure Brain | Determinism (same rig → identical bytes), landmark registry, projection singularity, spline C1, morph bounds, plumb locks, φ no-op, fuzz rig JSON | all pass | NOT RUN |
| Boundary | `render → sanitize → validate → assure → measure`: certificate counts equal measured SVG; sanitizer fixed point | all pass | NOT RUN |
| Contract | JSON Schema round-trip; TS types generated from schema; reject unknown fields; error taxonomy | all pass | NOT RUN |
| Architecture | FF-1 import boundary; FF-3 determinism; FF-4 certificate equality in CI | enforced | NOT RUN |
| Shell | Vitest: panel renders presets, keyboard labels, state invalidation on new render; build + lint clean | pass | NOT RUN |
| Security/privacy | No secrets in response/metadata; resource caps; demographic values absent from export | pass | NOT RUN |
| Performance | p95 static render for ≤64 facets vs provisional 50 ms SLO | measured, SLO confirmed or revised | NOT RUN |
| Accessibility | Keyboard-only render and export of a generated head | pass | NOT RUN |
| Existing baselines | backend 81, frontend 33 (documented) | re-run before and after the slice | NOT RUN this session |

Statuses are honest: no new code exists, so no new gate has been executed. `PASS` may only be recorded after the commands are run in the target environment.

---

## 10. Observability plan (Phase 3.11)

Structured log/metric events for: `request_id`, `schemaVersion`, `rigId`, `rigDigest` (not raw rig content), `landmarkCount`, `facetCount`, `renderMs`, `sanitizerWarnings`, `certificate.colors/nodes/paths`, error code. One trace span per render and one per assurance handoff. Alert only on error-rate or p95 breaches of the provisional SLO. No demographic values, user drawing bytes or secrets in logs. Operator runbook: how to reproduce a render from a digest, how to roll back a rig-version change, and how to disable the endpoint. `proposed`.

---

## 11. ADR and fitness-function register (Phase 3.12)

| ID | Decision | Revisit trigger |
|---|---|---|
| ADR-010 (proposed) | Single Python canonical kernel; no TS/WASM fork in v1; MODE D deferred | Mode D funded or render p95 above budget |
| ADR-011 (proposed) | φ / Marquardt overlay optional, off by default, aesthetic-only; no physiognomy claims | owner approves different framing or dataset licensing resolves |
| ADR-012 (proposed) | Head Geometry Brain separate from Vector Artifact Brain with a one-way ArtifactSink port | a durable, multi-process rig workflow appears (then consider a network) |
| ADR-013 (proposed) | No inference of age/sex/ancestry from user images; all such inputs explicit stylisation controls | explicit policy/owner decision |

**Fitness functions:** FF-1 forbidden imports in `backend/app/engines/parametric/**`; FF-2 generated TS types match the published JSON Schema; FF-3 determinism property; FF-4 certificate-measured equality; FF-5 benchmark harness (APP-025) consumes head renders once it exists.

**Existing docs to correct when this work starts:** `docs/product/BRAIN-BLUEPRINT.md:42,157` still describe INV-8 as absent and §12 calls ADR-003…006 proposed although they are written and APP-017/018 are `done-verified`. This is `observed` drift from `ROADMAP.md:29-36`.

---

## 12. Assumptions and open risks (Phase 3.13)

| Assumption / risk | Evidence | Confidence | Mitigation / due |
|---|---|---|---|
| Users want a head generator inside a raster→SVG studio | SPEC only; no repository ticket or telemetry | low | confirm with a user before building beyond the first slice |
| SPEC's canonical constants and empirical claims are correct | `documented`, untested; SPEC itself rejects most φ claims | medium for rational locks, low for anthropometric ranges | independent verification and cited source before shipping numeric datasets |
| Single Python kernel can meet interactive latency | `unknown`; no benchmark | low | measure p95 in the first slice; ADR-010 revisit trigger |
| 60 FPS Mode D is worth its cost | SPEC target 60 FPS, no demand evidence | low | defer behind kernel and gate |
| The new work does not conflict with the roadmap's non-goals | `ROADMAP.md:39` excludes tracing and pen tools, not procedural generation | medium | state the distinction in the first PR and re-check with the owner |
| Anthropometric dataset licensing/attribution | `unknown` | — | human review before including Farkas/Marquardt numbers |
| Blueprint owner and review date | unassigned | — | assign before implementation |

---

## 13. First vertical slice and build order (Phase 4 directives)

**Slice S1 — "deterministic head, certified artifact"** (no DB migration, no provider, no new UI framework):

1. `backend/app/engines/parametric/` — typed `HeadRigV1`, canonical landmark registry, projection, splines, morph deltas, SVG emitter; *pure*, no side effects. Include HG-1…HG-11 tests and FF-1/FF-3.
2. `POST /api/v1/head/render` beside `/svg/*` — converts the rig to SVG, hands it to the existing `ArtifactSink`/`assure`, returns SVG + `HeadRender` + certificate. No provider record or generation row is created; no secrets are touched.
3. Minimal shell panel (pose yaw/pitch/roll, age, one style preset) using the generated types; preview through the existing `finalSvg` path; certificate visible in `RightSidebar`; new controls keyboard-labelled.
4. Verification: run backend tests, frontend tests/lint/build, the FF gates and the p95 measurement; record `PASS`/`FAIL`/`NOT RUN` with commands in `docs/product/VALIDATION.md` before adding any of ranks 4–8.

**Explicitly excluded from S1:** magnetic snapping (Mode A), critique (Mode C), Asaro shading, φ overlay, poseable wireframe (Mode D), rig persistence, dataset licensing decisions.

**Gate to expand:** HG-1…HG-11 pass; certificate equals measured SVG; sanitizer fixed point; no new forbidden imports; shell builds clean; p95 measured and SLO either met or consciously revised. If the gate fails, fix the Brain before adding modes — do not add panels around an unproven kernel.

---

## 14. Decision requested before implementation

1. **Kernel location:** confirm Python (this blueprint's recommendation, ADR-010) or override to TypeScript/Rust-WASM.
2. **Scope:** approve S1 only, or include a specific additional mode.
3. **Dataset policy:** approve "stylisation-only" framing and deferral of Farkas/Marquardt numeric values, or commission the licensing review first.

S1 was implemented with the recommended defaults (Python kernel, S1 only, stylisation-only framing) and verified on 2026-12-03. The decisions above remain owner-reviewable for expansion beyond S1; ADR-010…013 record the consequences.
