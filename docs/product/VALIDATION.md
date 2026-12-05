# Validation record — cycle 2

Evidence labels follow the research convention: **observed** (measured here), **derived** (computed from observed values), **inferred** (judgement), **unknown**.

## APP-017 spike: does deterministic palette enforcement degrade geometry?

**Question** (`docs/product/RESEARCH.md`): the PDF asks for explicit colour-count control with predictable output geometry. If enforcing a count destroys the model's geometry, the feature cannot ship as a post-generation guarantee.

**Method** (observed): five deterministic reference images — solid, gradient, checkerboard, translucent-alpha, seeded noise — were vectorised with the bundled mock provider (`build_mock_svg`), sanitized through `validate_svg(repair=True)`, then passed through `enforce_palette(svg, target, "max")` for targets 2, 4, 6 and 8. Before/after geometry comes from `measure()`; `d` strings were compared element-by-element. Each run was repeated to check determinism and re-run on its own output to check idempotence.

| Source | Opaque before | Target | Opaque after | Nodes | Paths | Mean / max ΔE (CIE76) | Gradients collapsed | Deterministic | Idempotent |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| solid | 6 | 2 | 2 | 21 → 21 | 1 → 1 | 24.8 / 48.7 | 2 | yes | yes |
| solid | 6 | 4 | 4 | 21 → 21 | 1 → 1 | 5.0 / 45.3 | 1 | yes | yes |
| gradient | 6 | 2 | 2 | 21 → 21 | 1 → 1 | 20.6 / 78.3 | 1 | yes | yes |
| gradient | 6 | 4 | 4 | 21 → 21 | 1 → 1 | 8.7 / 26.1 | 1 | yes | yes |
| checker | 6 | 2 | 2 | 21 → 21 | 1 → 1 | 48.1 / 102.6 | 1 | yes | yes |
| checker | 6 | 4 | 4 | 21 → 21 | 1 → 1 | 3.5 / 10.5 | 1 | yes | yes |
| alpha | 6 | 2 | 2 | 21 → 21 | 1 → 1 | 45.5 / 72.7 | 1 | yes | yes |
| alpha | 6 | 4 | 4 | 21 → 21 | 1 → 1 | 0.1 / 0.8 | 1 | yes | yes |
| noise | 6 | 2 | 2 | 21 → 21 | 1 → 1 | 12.2 / 32.9 | 2 | yes | yes |
| noise | 6 | 4 | 4 | 21 → 21 | 1 → 1 | 6.0 / 17.9 | 1 | yes | yes |

Targets 6 and 8 were no-ops in all five cases (6 → 6, ΔE 0), as expected when the source already satisfies the target.

**Observed**: every `d` attribute, node count and path count was byte-identical before and after enforcement in all 20 runs. No run reported `exceeds-target`. Translucent paints survived as alpha variants; at target 4 the alpha corpus measured 4 opaque colours plus 1 translucent tint.

**Derived**: geometry degradation under the palette pass is zero by construction — the pass only rewrites colour declarations, never geometry attributes. The measurable cost is colour: mean ΔE ranges 0.1–48.1 at target 4 and 12.2–48.1 at target 2; the checkerboard at target 2 is the worst case (max ΔE 102.6) and is also the case where two gradient stops collapse onto one colour.

**Decision** (inferred): ship the pass as an opt-in guarantee. Default `color_mode="unlimited"` preserves existing output. `max` is the safe default for constrained work; `exact` reports when the source has fewer colours than requested. Report ΔE and gradient collapses in the certificate so the cost is visible rather than hidden. Never claim geometric fidelity from this spike: it only establishes that geometry is untouched by our pass, not that the model's shapes match the reference image.

**Bug found by the spike** (observed): the measurer initially counted SVG's implicit black fill on `<line>` elements as a visible colour, so the certificate reported one more palette entry than was actually painted. Fixed in `artifact.py` and `palette.py`; locked by `test_line_default_fill_is_not_a_phantom_colour`. The post-fix API test asserts `colors.opaque == palette.after_opaque`.

## Automated checks

- `backend`: 59 tests passing, covering measurement, palette properties (count, geometry invariance, determinism, idempotence, alpha preservation, strict mode, transparent stops, line default fill), assurance order, provenance allow-list, sanitizer fixed point, client/server allow-list agreement, external `url(...)` targets, generation certificate and export metadata. Final run used the uv project environment with `-c backend/pyproject.toml`, an explicit `backend/tests` path and `--basetemp=backend/.pytest-basetemp`; the default shell Python has no `pytest` installed.
- `frontend`: 26 tests passing (`npm test -- --run`), `npm run lint` clean, `npm run build` successful.

## Independent review cycle (2026-12-02)

A fresh reviewer saw only the committed diff and the cycle-2 acceptance criteria. **Observed:** no P0; three P1, one P2 and one stale-record finding. All were fixed with regression tests and the full suites were rerun.

| Finding | Root cause | Regression lock |
|---|---|---|
| Direct export crashed without provenance | `attach_certificate` rewrote `blocks[-1]` on an empty list | `test_export_certificate_without_provenance` |
| Certificate palette disagreed with measurement | `<line>` implicit fill and zero-opacity stops entered the quantiser but not the measurer | `test_line_default_fill_is_not_a_palette_entry`, `test_fully_transparent_stop_is_not_a_palette_entry`, `test_certificate_palette_count_matches_measurement_with_transparent_stop` |
| Exported SVG could lack `<desc>` | Export passed `None` as the description and `svg-browser` deleted existing descriptions | `test_export_profiles_keep_accessible_semantics` |
| Preview kept external `url(...)` values | Client checked attribute names but not URL targets | incrementalSvg `external url()` test plus `test_external_url_targets_are_removed_from_presentation_attributes` |
| Certificate went stale after manual edits | `setFinalSvg` left the measured generation certificate in the store | artifactUi edit-invalidation test; completion handler now sets the certificate after `setFinalSvg` |

**Derived:** the published palette count and the certificate now come from the same visibility rules on all tested paths; no count claim is made from a value the measurer would ignore.

## UI/UX re-audit (2026-12-02)

A source-and-token audit scored the frontend **53/100** with 26 findings (4 P0, 11 P1, 7 P2, 4 P3). The user chose all 26. After the grouped fixes, the re-audit is **85/100**, with open P0 **0** and open P1 **0**. The complete scorecard, per-finding fixes and measured OKLCH→sRGB→WCAG contrast table are in `docs/product/UI-UX-AUDIT.md`.

**Observed after the fix:** light primary CTA text improved from 2.47:1 to 5.64:1, dark primary CTA text from 11.08:1 to 7.81:1, light warning text from 3.65:1 to 4.66:1, light control border from 1.43:1 to 3.71:1 and dark control border from 1.23:1 to 3.29:1. All exceed their 4.5:1 text or 3:1 non-text thresholds. Frontend 26/26 tests, lint and production build remained clean; backend 59/59 tests remained clean.

### Live browser render check

**Observed:** the app was run locally and rendered in real Chrome at 1536, 1280, 1024, 768 and 500 CSS px. Captures are in `docs/product/live-test/`. The 1024px render exposed a brand wrap and the 768/500px renders exposed a missing Settings entry; both were fixed and re-captured. After the fixes no page-level horizontal overflow or clipped primary control was visible at the tested widths, and the status bar's horizontal scroll was confined to the status bar.

**Derived:** the live pass closes the rendered-layout checks down to 500px. It does not certify 375px or 320px, because Chrome's minimum window width and the unavailable browser extension prevented a clean device-toolbar capture in this host.

### Graphic-design audit implementation

**Observed:** all five audit findings were implemented and re-rendered. The Settings dialog now wraps its action row so “Add provider” is fully visible; the left sidebar and Vectorize action appear at 1280 CSS width; the empty Code pane shows “No document” instead of an XML warning; `EmptyState` titles use `text-h3`; duplicate type aliases are documented by role. Three regression tests lock the title tier, neutral code state and wrapped action row.

**Verified:** frontend **29 passed**, lint clean, production build clean. Audit score improved from 79/100 to **86/100** with 88% coverage; no open P0 or P1 from that audit.

## Still unknown

- Model-level colour fidelity after enforcement for real providers. **Observed 2026-12-02:** a live generation with `qwen/qwen3.8-omni-flash:free` was rejected with HTTP 429 `free_token_quota_exceeded` before producing output, so no real-provider certificate exists. Only the deterministic mock provider was exercised over live HTTP. Switching to a paid model would require explicit approval and was not done.
- Whether users prefer `max` or `exact` as the default once the control is exposed; the product keeps `unlimited` as the compatibility-preserving default.
- Exact UI rendering at 375px and 320px CSS width, optical icon centering, screen-reader output, measured 60-30-10 area distribution and a visual diff of light/dark button states. Real renders were observed at 500/768/1024/1280/1536px; the UI re-audit score remains token-derived rather than a full rendered-capture certification.

## Parametric head cycle — baseline and APP-026 (2026-12-03)

**Baseline observed before code:** backend suite exited 0 with 81 passing dots (`backend/.venv/Scripts/python -m pytest -q`); frontend `npm test -- --reporter=dot` reported 6 files / 33 tests passed and `npm run lint` (`tsc --noEmit`) exited 0. Branch `build/2026-12-03` created from clean `main` at `c709d0a`; the blueprint was committed alone as `2f39c6b`.

**APP-026 observed:** `backend/.venv/Scripts/python -m pytest -q tests/test_parametric.py` exited 0 with 10 passing dots. The kernel smoke check emitted 4,887 bytes with digest `sha256:0e743decaa9a0ecf`, 36 landmarks and 6 splines; two renders were byte-identical; `sanitize_svg` reported no errors and returned the same bytes (fixed point); `validate_svg(..., repair=True)` reported valid.

**Derived:** geometry is separated from the artifact Brain by construction — the kernel imports no transport, storage, host or clock module, and the import-boundary test enforces it. The initial emitter was *not* a sanitizer fixed point because stable ids were missing on `svg`/`title`/`desc`; explicit ids and ET-compatible self-closing spacing were added, then the fixed-point test passed.

**Full suite after APP-026:** backend exited 0 with 91 passing dots (81 baseline + 10 new).

**APP-027 observed:** `test_head_api.py` passed 4/4. `GET /head/default` returned schema `1.0.0`, 36 landmarks, 6 chains and no quaternion field. `POST /head/render` with `color_mode=max, color_count=4, optimize_preset=balanced` returned a certificate whose measured `colors.actual` was ≤ 4 and equal to `palette.after_actual`; the SVG passed validation, was a sanitizer fixed point, carried `role`/`title`/`desc`, and contained provenance with `mode=parametric-head` and the rig digest as `generationId`. A configured `xkiro_api_key` did not appear in the response. Repeated identical requests returned identical SVG and certificate bytes, and `GET /generations` stayed empty. Unknown landmark ids and a degenerate camera both returned structured 422 `validation_error`.

**Full suite after APP-027:** backend exited 0 with 95 passing dots (91 + 4 new). `docs/api.md` documents both endpoints and the pure-render contract.

**APP-028 observed:** `npm test -- --reporter=dot` reported 7 files / 34 tests passed; `npm run lint` and `npm run build` exited clean, with a separate `HeadPane` chunk emitted. The new vitest case loads the canonical rig, changes yaw to 20°, renders through the mocked endpoint, asserts the submitted rig, and confirms the store's `finalSvg`/`certificate` and the rendered digest/count readout. The store's `setFinalSvg` re-canonicalises ids, so the test asserts the published SVG contains `<svg>` rather than byte equality with the API payload.

**Latency observed (local ASGI, 2026-12-03):** 100 in-process kernel renders gave p50 0.746 ms, p95 1.369 ms, max 1.718 ms. 40 certified endpoint requests gave p50 21.6 ms, p95 42.5 ms, max 50.1 ms. The provisional 50 ms static-render SLO is met on this host, but this is not a production-hardware benchmark; real browser interaction and the 60 FPS mannequin remain NOT RUN.

### Independent review and fixes (2026-12-03)

A fresh reviewer inspected `c709d0a..HEAD` without the builder's summary and reported one P0, two P1 and five P2 findings. All were fixed and retested:

- **P0 quaternion convention:** the quaternion components were reversed, so the default head rendered upside down. Fixed to `(cos θ/2, sin θ/2, …)` in (w,x,y,z) order. A regression test now asserts crown < eye < chin in viewport coordinates and that a 90° X rotation yields the expected quaternion.
- **P1 rig id injection / 500:** `rigId` is now pattern-restricted and emitted with `quoteattr`; unparseable assurance output is caught and mapped to 422. A test asserts `evil" onload="…"` never produces an SVG.
- **P1 stale published artifact:** editing any rig control now clears `finalSvg` and `certificate` from the store; a vitest case asserts invalidation.
- **P2 spline continuity:** implemented true centripetal (α=0.5) knot spacing with explicit wrap-around for closed chains; tests assert tangent continuity at open and closed knots.
- **P2 projection scale:** the earlier formula divided by `D−Z` without normalising by `D`, and treated focal length as camera distance. The lens now scales magnification and perspective divides by `(D−Z)/D`; the default head spans ~608 px vertically in the 1000 px viewport instead of ~43 px. A test bounds that height.
- **P2 misc:** `docs/api.md` now distinguishes FastAPI `detail` 422s from structured geometry errors; the import-boundary test parses AST rather than scanning strings; focal length is live; ADR numbers were corrected to 010–013 to avoid colliding with the existing proposed ADR-006.

**Final verification after fixes:** backend exited 0 with 99 passing dots; frontend 7 files / 35 tests passed, `npm run lint` and `npm run build` clean.

**Known limitation:** the browser's XML serializer writes `/>` where the server writes ` />`. Certificate counts and element identity are unchanged, but the recorded `size_bytes` describes the API bytes, not the re-serialised preview bytes. The test compares on a normalised form; aligning both serializers is a separate hardening item. Visual appearance is inferred from projected landmark coordinates — no SVG rasteriser was available in this environment, so a rendered-image check is NOT RUN.

**Not run:** real-provider work, UI performance p95, screen-reader checks, and the remaining APP-027/028 gates.

## 2026-12-05 hardening cycle

| Command | Result |
|---|---|
| `cd backend && PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests` | 138 passed (baseline 124; 14 new regressions) |
| `npm --prefix frontend test -- --run` | 12 files, 56 passed (baseline 9 files, 51 passed) |
| `npm --prefix frontend run lint` | clean |
| `npm --prefix frontend run build` | clean, `dist/assets/index-DUS2y0HW.js` emitted |
| Export smoke (`build_export`) | SVGZ gzip header, PDF `%PDF-`, EPS `%!PS-Adobe`, DXF `SECTION` present |
| Deep-chain regression | 1,100-hop `<use>` chain returns `reference-depth` warning, no exception |
| Auth regression | `/api/v1/providers` 401 without token, 200 with bearer; SSE query token reaches 404 route |

Not executed in this cycle: packaged installer, Electron runtime, nginx container, live provider calls, clean-machine install, code signing.

### Cold diff review follow-ups

An independent read-only pass over the uncommitted diff found and fixed: (1) TypeScript type annotation in `main.cjs` (P0, Electron would not load); (2) limit flags not breaking the outer take loop; (3) CORS ordering and security headers on early errors; (4) unsafe `re.sub` replacement string from a duplicate id; (5) DXF parser `IndexError` on truncated paths; (6) slot leak on cancellation; (7) stale certificate after manual edit; (8) CodeMirror edits bypassing history/autosave; (9) compose proxy trust so nginx can reach the backend without a token. Re-verified after fixes: 137 backend passed, 55 frontend passed, typecheck/build clean, `node --check` clean for both Electron scripts.

### Bug Hunter follow-up (sealed `4759199`)

A second evidence-gated pass over the hardening commit found three confirmed defects and fixed them with regressions:

| Fix | Regression | Result |
|---|---|---|
| SSE `?token=` values are URL-decoded before comparison | `test_sse_query_token_is_url_decoded` | 138 backend passed |
| Autosave PATCHes are serialized; late responses cannot overwrite newer edits or repaint save state after reset | `autosave.test.ts` | 56 frontend passed |
| Removed the dead print-window `exportPdf` helper | static reference check | typecheck/build clean |
| Compose publishes the frontend on `127.0.0.1:5173` instead of all interfaces | YAML review; `docker compose config` not run (Docker unavailable) | default profile is local-only |

One candidate remains without a code change: Electron's blanket permission denial may block `navigator.clipboard.writeText` on platforms that request `clipboard-sanitized-write`. It needs a runtime check before widening the permission allowlist.

## 0.3.3 release build (2026-12-05)

| Check | Result |
|---|---|
| Backend runtime rebuild (`package_backend.py`) | backend and MCP executables rebuilt |
| Packaged backend `/health` | `0.3.3` |
| Bundled frontend `/` | 200, `text/html` |
| Packaged export smoke | SVGZ gzip, PDF `%PDF-`, EPS `%!PS-Adobe`, DXF `SECTION` |
| Packaged provider-key write | SQLite value starts `enc:v1:`; plaintext absent |
| Windows installer | `Ai_Vector_Studio Setup 0.3.3.exe`, 160,571,317 bytes, unsigned |
| Installer SHA-256 | `b76fb3ded1f2f7627ef4f5d3493f30875c1a8d19ab0e3a8e0398cd60b74c7c42` |
| Executable metadata | FileVersion `0.3.3`, ProductVersion `0.3.3.0` |
| `app.asar` package version | `0.3.3` |

Not executed: clean-machine install/launch, code signing, real-provider generation, screen-reader checks, Docker runtime, Electron clipboard-permission runtime test.

## Review implementation wave (2026-12-05)

Full implementation of the remaining review recommendations (see
`REVIEW-IMPLEMENTATION-2026-12-05.md` for the recommendation-by-recommendation
map).

| Check | Result |
|---|---|
| Backend suite | 159 passed (includes new suites: production features, centreline/primitives/gradients, local model manager, benchmark, scoped keys, batches) |
| Frontend typecheck | clean (`tsc --noEmit`) |
| Frontend suite | 57 passed (includes local-model runtime detection UI regression) |
| `avel benchmark` end-to-end | JSON + Markdown report written; outline SSIM 0.9952 on synthetic image |
| `local-model` provider | registered, keyless, loopback-only (remote host rejected), scan endpoint live |
| ASE export | menu entry added; binary download via base64 path verified by tests |

Not executed: real local-runtime scan against a live Ollama/LM Studio install,
signed installer rebuild for the new features (next release), Docker runtime.

## 0.3.4 release build (2026-12-05)

| Check | Result |
|---|---|
| Backend runtime rebuild (`package_backend.py`) | backend and MCP executables rebuilt with the review-implementation wave |
| Packaged backend `/health` | `0.3.4` |
| Packaged `/api/v1/provider-types` | includes `local-model` |
| Packaged runtime scan `GET /api/v1/providers/local-runtimes` | live; 8 loopback ports probed |
| Packaged local-model provider creation | keyless, `continuation` capability true |
| Bundled frontend | `resources/frontend-dist/index.html` present with app root |
| Packaged export smoke | SVGZ gzip, PDF `%PDF-1`, EPS `%!PS-A`, DXF `SECTION`, ASE `ASEF` |
| Packaged provider-key write | SQLite value starts `enc:v1:`; plaintext absent |
| Packaged scoped API key | issued with `read` scope, revoked immediately |
| Windows installer | `Ai_Vector_Studio Setup 0.3.4.exe`, 160,990,426 bytes, unsigned |
| Installer SHA-256 | `88628e4766ba91f2af923b769dc7d4404b86de85992441bfb9cf895022a0cc55` |
| Executable metadata | FileVersion `0.3.4`, ProductVersion `0.3.4` |
| `app.asar` package version | `0.3.4` |

Not executed: clean-machine install/launch, code signing, live local-runtime generation
against Ollama/LM Studio, real remote-provider generation, screen-reader checks,
Docker runtime, Electron clipboard-permission runtime test.
