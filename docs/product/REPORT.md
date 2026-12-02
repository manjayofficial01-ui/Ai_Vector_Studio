# Product report: Vector Studio (2026-12-02, cycle 2 continuation, mode `modernize`, stage 9)

## 1. Summary

The artifact-contract cycle is now committed, independently reviewed and hardened. The product measures and enforces a palette on the published SVG, emits a certificate, guarantees accessible SVG semantics, and authors provenance on export without exposing credentials. The independent review found no P0; four code findings and one stale-record issue were fixed with regression tests. Backend tests went from the cycle baseline of 32 to 59, frontend tests from 19 to 26, with lint and production build clean. A live HTTP run with the mock provider confirmed the end-to-end certificate and export contract. A genuine multimodal generation could not be verified because the configured free-model quota was exhausted (HTTP 429); this is an environment blocker, not a passing result.

## 2. Needs your decision

| Decision | Recommendation |
|---|---|
| Use a paid multimodal endpoint to finish real-provider verification, or wait for the free quota to reset | Wait for reset first; the mock-over-HTTP path is verified and no new cost has been incurred. Approve a paid endpoint explicitly if waiting is not acceptable. |
| Start APP-019 undo/redo, APP-023 reference-assets port, or APP-025 benchmark harness | APP-025 next: it is the only remaining item that can publish measured numbers across providers. |
| Publish, deploy or push this branch | Not done. Requires your explicit approval. |

## 3. Status of every backlog item

### Completed and verified

| ID | Item | Evidence | Commit |
|---|---|---|---|
| APP-001..008 | Backend, provider, SVG, API and frontend foundations | Observed test suites and live HTTP smoke paths recorded in `PROGRESS.md` | `b0de57c` |
| APP-011, APP-012 | Tests, hardening, independent review | 59 backend / 26 frontend tests; earlier review and this cycle's fresh review | `b0de57c`, `c2786bc` |
| APP-013..016 | Electron shell, desktop integration, packaged backend, xKiro providers | Packaged resources, health/API checks, three prior live generations | `c0a85c0`, `c00c5cd`, `73598d1` |
| APP-017 | Deterministic palette enforcement | Spike in `VALIDATION.md`; `test_palette.py` including transparent-stop and line-fill cases; API count equality | `fb3bc53`, `c2786bc` |
| APP-018 | Artifact certificate | `test_artifact.py`, `test_assurance.py`, API contract test, UI test; certificate invalidated on edit | `fb3bc53`, `c2786bc` |
| APP-020 | Server-side attribute allow-list | Sanitizer fixed point, client ⊆ server allow-list, external `url(...)` removal | `fb3bc53`, `c2786bc` |
| APP-021 | Accessible SVG semantics | Generated and exported role/title/desc asserted in API and `test_engines.py`; manual screen-reader check still unverified | `fb3bc53`, `c2786bc` |
| APP-022 | Optimiser in generation path | Opt-in preset, before/after nodes and bytes reported, default `none` | `fb3bc53` |
| APP-024 | Export provenance | Allow-listed fields, settings digest, no credential material; verified again over live HTTP | `fb3bc53` |

### Completed but unverified

| ID | Why it could not be verified | How to verify |
|---|---|---|
| APP-009 | Fidelity metrics shown but not checked in a browser/GUI in this session | Open the compare pane with a real generation |
| APP-010 | Docker daemon unavailable | Run `docker compose up` with a running daemon |
| Real-provider palette fidelity | Free-model quota returned HTTP 429 before output | Retry after quota reset or with an explicitly approved paid endpoint |

### Planned, not implemented

| ID | Priority | Reason deferred |
|---|---|---|
| APP-019 undo/redo | P1 | Independent work; no evidence yet that the XML-editing ceiling blocks users |
| APP-023 reference-assets port | P2 | Architecture cleanup, not user-visible |
| APP-025 benchmark harness | P1 | Needs a multi-provider reference set and available quota |

### Blocked or awaiting approval

| Item | Blocker | What unblocks it |
|---|---|---|
| Live real-provider verification | HTTP 429 `free_token_quota_exceeded` from `qwen/qwen3.8-omni-flash:free` | Quota reset or explicit approval for a paid endpoint |
| Publish/deploy | Always-ask approval gate | Your explicit instruction |

## 4. Concept and sketch

Vector Studio reconstructs a reference image into editable SVG using a model-in-the-loop pipeline: normalize the image, stream SVG from a provider, sanitise it, apply deterministic assurance and publish a measured artifact. The competitive research established that the reviewed document's Phase 01 describes a classical raster tracer, which is a different product; its useful contribution is a requirements catalogue. The cycle-2 sketch therefore added a post-generation assurance stage rather than a second tracing engine. Nothing changed in the core concept after this gate.

## 5. Bugs: test, fix, retest

| Severity | Bug | Root cause | Regression lock |
|---|---|---|---|
| P1 | Direct SVG export crashed | Certificate block wrote to `blocks[-1]` when provenance was absent | `test_export_certificate_without_provenance` |
| P1 | Palette count disagreed with certificate | Phantom `<line>` fill and zero-opacity stops entered the quantiser but not the measurer | `test_line_default_fill_is_not_a_palette_entry`, `test_fully_transparent_stop_is_not_a_palette_entry`, assurance equality test |
| P1 | Exported SVG could lack `<desc>` | Export passed `None` as description; `svg-browser` deleted existing descriptions | `test_export_profiles_keep_accessible_semantics` |
| P1 | Preview kept external `url(...)` targets | Client sanitised attribute names but not URL values | Frontend `external url()` test plus server URL test |
| P2 | Certificate stale after manual edit | `setFinalSvg` left the generation certificate in the store | `artifactUi` invalidation test; completion sets certificate after final SVG |
| P3 | Recorded test counts stale | Documents still said 51/24 | Updated to 59/26 in README, CHANGELOG, VALIDATION and this report |

No P0 finding is open. No bug was closed without a test and a full-suite rerun.

## 6. Research and teardown

`docs/research/vector-art-competitive-research.pdf` was reviewed in cycle 2: 31 competitor claims rechecked against live sources (26 confirmed, 4 partly confirmed, 1 contradicted), and all 231 inventory items mapped to code pointers. The central requirement — a numeric colour count — was absent and is now implemented as a measured guarantee rather than a prompt request. No reverse engineering of third-party binaries was performed. Features deliberately not built remain: a classical tracer, a pen-and-Bézier authoring workspace, raster adjustment sliders, print colour management and a hosted batch platform.

## 7. UI/UX changes

Advanced settings expose colour-count mode, target, transparency counting and optimisation preset. The right sidebar shows measured certificate values including palette ΔE and warnings. Manual edits now clear the certificate instead of showing pre-edit counts. Accessibility is code-verified on every export profile; a manual screen-reader session remains unverified.

A full UI/UX audit was then run on the actual source and tokens. It scored **53/100** with 26 findings (4 P0, 11 P1, 7 P2, 4 P3). The user chose to apply all 26. The fixes rebuilt the colour system around `oklch(0.60 0.16 168)`, moved the body to 16px with a six-step type scale, split Inter and JetBrains Mono by role, hardened the top bar, tab strip and settings dialog at narrow widths, added dialog focus trapping/restoration, two-step provider deletion, keyboard export-menu navigation, tab ARIA semantics, drawer scrims, pressed states and larger icon hit areas, and added a favicon. The re-audit is **85/100** with zero open P0 or P1; see `docs/product/UI-UX-AUDIT.md` for the complete scorecard and measured contrast table.

## 8. Architecture and dependencies

The generation path now runs optimise → palette → accessibility → provenance → measure. The certificate reports the published bytes, not the request. No framework or runtime was upgraded; no new dependency was added in this cycle.

## 9. Verification

- Baseline at cycle start: backend 32, frontend 19.
- Final observed on the committed tree: **backend 59 passed** (uv project environment, explicit `-c backend/pyproject.toml` and `backend/tests` path, `--basetemp=backend/.pytest-basetemp`), **frontend 26 passed** (`npm test -- --run`), `npm run lint` clean, `npm run build` successful (index 235.59 kB / 72.73 kB gzip; CodeMirror chunk 444.72 kB).
- Live browser render observed in real Chrome at browser window widths of 1536/1280/1024/768/500 px. Two narrow-viewport defects found there — a 1024px brand wrap and a hidden Settings entry below `md` — were fixed and re-captured. Screenshots are in `docs/product/live-test/`. Exact 375px/320px captures remain unverified.
- Graphic-design audit implementation verified: wrapped Settings CTA, visible Vectorize action at 1280 CSS width, neutral “No document” Code state and `text-h3` empty-state titles. Frontend suite rose to **29 passed**; audit score 79 → **86/100**.
- 0.2.0 Windows installer built at `frontend/release-ai-0.2.0d/Ai_Vector_Studio Setup 0.2.0.exe` (136.8 MB, SHA-256 `002fd2f1405223a5187bb73e478d49b683125325ee5d98ae0498d58e87386290`). Embedded metadata reads ProductName `Ai_Vector_Studio`, ProductVersion `0.2.0`, CompanyName `Manjay Dongol`, LegalCopyright `Copyright © 2026 Manjay Dongol`. The rebuilt backend answered `/health` (`{"status":"ok","service":"ai-vector-studio","version":"0.2.0"}`) and `/api/v1/providers`; the installer is unsigned and has not been installed on a clean machine.
- Live HTTP with mock provider: completed generation, certificate `vector-studio/artifact/1`, requested 3 / `after_opaque` 3, `colors.opaque == palette.after_opaque`, accessible semantics present, provenance and certificate embedded, no credential material in export.
- Live real provider: blocked by HTTP 429 free-token quota; no output and therefore no certificate. **UNVERIFIED**, not a pass.
- Docker daemon and GUI launch: **UNVERIFIED** in this session. The packaged app exits with code 0 without a window; a minimal Electron probe reproduces the exit and reports `Node.js v20.18.0` / `MODULE_NOT_FOUND: 'electron'` because the host sets `ELECTRON_RUN_AS_NODE=1`. The pre-rename build behaves identically, so this is a harness constraint, not a regression.
- Final verification: 33 frontend tests, clean `tsc --noEmit`, successful production build, 81 backend tests. Model discovery and MCP stdio server verified over live sessions.

## 10. Risks and limitations

The product cannot currently demonstrate real-provider colour fidelity until quota resets or a paid endpoint is approved. The palette count is measured on SVG declarations, not on rasterised pixels, so it is a declaration-level guarantee. A translucent tint is preserved and may make `colors.actual` exceed the opaque target; this is reported explicitly. Manual screen-reader, Docker and GUI checks remain outstanding.

## 11. Rollback and next steps

Branch `modernize/2026-12-02`, base `6141c24`. Artifact-contract commits: `fb3bc53` (artifact contract), `972ab8e` (report/state), `c2786bc` (review fixes). UI/UX commits: `0e00e49` (tokens/typography/favicon), `1535339` (dialog focus and shell semantics), `90a32b3` (control states and top-bar responsiveness), `593aa0c` (pane density, icons and numeric typography), `2dea490` (audit record), `1388f32` (state records), `36f10a8` (live-found narrow-width fixes), `0ba9cbc` (design-audit fixes). Roll back the UI work with `git revert 0ba9cbc 36f10a8 1388f32 2dea490 593aa0c 90a32b3 1535339 0e00e49`; no data migration or production change was made. Next priorities: (1) close the exact 375px/320px and screen-reader checks, (2) rerun real-provider generation after quota reset, (3) APP-025 benchmark harness, (4) desktop GUI check, (5) Docker Compose check, (6) APP-019 undo/redo if user evidence supports it.
