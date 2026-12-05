# PROGRESS — Vector Studio

## Probe (observed 2026-12-02)
- Workspace `D:/000000 Lab/Unlimited Vector`: empty, no files. Git initialized this session.
- Node `v22.22.2`, npm `10.9.7`, Python `3.13.14` — observed via shell.
- Browser automation, cloud activation and site publishing were not confirmed available; treated as `unknown` and not used. No credentials or paid services were created.
- Reference README fetched from GitHub; preprocessing and prompt facts recorded in `RESEARCH.md`.

## Mode
`build` — full autonomy granted by the user. Stage gates logged, not awaited. Always-ask items (publish, credentials, production, paid services) respected.

## Stage
Stage 1–9 executed. Build complete; release artifacts written.

## Verification evidence (observed)
- `backend/.venv/Scripts/python -m pytest` → **24 passed**.
- `frontend/npm test` → **2 files, 10 tests passed**.
- `frontend/npm run lint` → clean.
- `frontend/npm run build` → success; initial chunk 224.78 kB (69.45 kB gzip), CodeMirror lazy chunk 444.72 kB.
- **Live HTTP smoke test (observed):** uvicorn started, `/health` 200, project + PNG upload + mock provider + generation completed in 1 take, 1342-byte valid SVG with 17 semantic elements and stable ids; `/`, `/docs`, `/api/v1/providers` all 200.
- Independent review found 3 P1 issues; all fixed with regression tests (stable ids for layer editing, external URLs in presentation attributes, unsafe PDF export) plus P2 fixes (image_input capability gate, SSE header preference, structured scene-plan wiring, cancellation polling, multi-subscriber broker, broader SSRF address checks).
- Docker daemon and browser automation not probed as usable; Docker Compose runtime and visual UI checks are `UNVERIFIED`.

## Session log
- 2026-12-02: environment probe, research evidence, concept/research/sketch/ADRs/architecture/design system written and committed.
- 2026-12-02: backend engines, API and tests implemented; fixed FastAPI 204 route assertion, provider capability defaults, settings deserialization, response parsing and sanitization severity.
- 2026-12-02: frontend design tokens, app shell, streaming store, safe incremental preview, editor, layers, compare, replay, export implemented; fixed typecheck errors and code-split heavy panes.
- 2026-12-02: Docker, env example, installation/API/custom-model/limitation docs and roadmap written.

## Electron desktop cycle (2026-12-02, later session)
- Added Electron 33.2.0 shell with contextIsolated/sandboxed preload, native menu, native open/save dialogs, window-state persistence and CSP.
- Frontend now uses native dialogs when `window.desktopApi` exists; Inter/JetBrains Mono are bundled locally for offline use.
- Backend accepts `VECTOR_STUDIO_STATIC_DIR`; `package_backend.py` builds a PyInstaller one-file backend.
- Observed: `npm run electron:pack` produced `frontend/release/win-unpacked/Vector Studio.exe` with backend and frontend resources. Bundled backend exe answered `/health`, `/` and `/api/v1/providers` on port 8123.
- Typecheck clean, 10 frontend tests pass, 24 backend tests pass (stability rechecked over 8 consecutive runs).
- Unverified: full installer targets (NSIS/DMG/AppImage) and an actual GUI launch.

## Exact next step
Run the application with a real configured multimodal endpoint, exercise the visual UI in a browser/GUI, and verify Docker Compose with a running daemon. No code change is pending; these are environment-limited verifications.

## Evidence labels
Claims use `observed`, `derived`, or `inferred`. Nothing untested is described as passing.

## xKiro provider cycle (2026-12-02, later session)
- **Observed:** live `GET /v1/models` returned 108 models. `qwen/qwen3.8-omni-flash:free`, `qwen/qwen3.8-max:free` and `sensenova/sensenova-6.8-flash-lite` are free vision chat models. `sensenova/sensenova-u1.5-lite` is an image-generation model and returns HTTP 400 on chat completions.
- **Observed:** the existing adapter successfully generated a valid SVG from an image with Qwen Omni Flash, but ignored mid-stream error frames and omitted `stream_options.include_usage`. SenseNova 6.8 initially returned a mid-stream `service_unavailable` frame after 63 s; the old parser silently dropped it.
- Implemented `backend/.env` server-side bootstrap: `XKIRO_BASE_URL`, `XKIRO_API_KEY`, `XKIRO_MODEL_IDS`. Startup fetches the live catalog, skips non-chat models and seeds providers with `api_key_env=XKIRO_API_KEY`; the raw key is not copied into SQLite or the browser.
- Hardened `openai-compatible`: real chat probe in **Test connection**, catalog-derived capabilities, requested usage frames, explicit mid-stream error handling, and provider error details included in generation failures. Added per-model reasoning presets (`off` / `none`) to avoid long pre-content delays.
- Fixed an SSE subscriber race: the broker now keeps a bounded event buffer and subscribes before replay, so `job.started` cannot be lost between persistence replay and live fan-out. Also fixed persisted-event replay to parse wire-shaped records (`jobId`) through `Event.from_wire()` instead of snake_case constructor arguments.
- **Observed verification:** backend suite **32 passed** (24 original + 8 new); frontend **10 tests passed**, lint clean, production build clean. Live API runs through uvicorn completed with Qwen Omni Flash (117 deltas, 717-byte SVG), Qwen Max (96 deltas, 659-byte SVG) and SenseNova 6.8 Flash-Lite (39 deltas, 811-byte SVG), all in one take. Flash output validated `valid=true`, `complete=true`, zero issues; export produced 631 bytes of SVG; replay contained 117 frames. The invalid SenseNova U1.5 model was rejected by the provider test endpoint with the API's explanatory 400 message.

## Exact next step
Exercise the Electron/desktop GUI with the now-configured xKiro providers and verify Docker Compose with a running daemon. Backend inference, streaming, validation, replay and export are now verified with real provider output.

## Desktop image-input cycle (2026-12-02, later session)

- **Observed:** the packaged desktop app could not take an image from the native dialog. Reproduced in the real Electron app: `Refused to connect to 'data:image/png;base64,...' because it violates ... "connect-src 'self' ws: wss: http://127.0.0.1:*"` followed by `Uncaught (in promise) TypeError: Failed to fetch`. The failure was silent — no error, no upload, no notification. Cause: the renderer re-read a `data:` URL with `fetch()`, and the desktop CSP does not permit `data:` in `connect-src`.
- **Fixed** by transferring the file's raw bytes over IPC as a `Uint8Array` instead of a base64 data URL, and building the `File` from those bytes in the renderer (with a base64 fallback that decodes via `atob`). Also added upload pre-flight validation (type, size against `GET /api/v1/config/public`) and surfaced every failure as a notification instead of swallowing it.
- **Observed verification:** native dialog, drag and drop and clipboard paste all load an image in the real app (`sample.png loaded · 320×240`); the same three paths verified in the packaged build at `frontend/release-fixed/win-unpacked`. Frontend suite 19 tests (9 new), typecheck clean, backend suite 32 passed. Rebuilt package hash-verified against the fixed sources.
- The image-input work is **not committed** — the working tree also holds the user's separate xKiro provider work, so the fix was left uncommitted rather than mixed into one commit.

## Competitive research and Brain cycle (2026-12-02, later session)

- **Reviewed** `docs/research/vector-art-competitive-research.pdf` — a 27-page competitive study of Adobe Illustrator, CorelDRAW, Vectorizer.AI, Inkscape and Vector Magic, with a 231-item feature inventory. The file arrived mis-named with a `.png` extension; it is a PDF (header `%PDF-1.4`).
- **Evidence base created** in `docs/research/evidence/`: 31 competitor claims re-verified against live vendor documentation (26 confirmed, 4 partly confirmed, 1 contradicted — the CorelDRAW "preserves object hierarchy" claim is false); the 231-item inventory mapped item by item against the codebase with code pointers (29 implemented, 75 partial, 127 absent, 0 unknown); a market sweep for competitors and 2025-26 shifts the document misses.
- **Delivered** `docs/product/BRAIN-BLUEPRINT.md` (Brain topology, weighted feature matrix, invariants, threat model, contract map, ADR and fitness-function register) and a rewritten `docs/product/RESEARCH.md` (cycle 2), plus a cycle 2 backlog of nine items in `ROADMAP.md`.
- **Central finding:** the document's core requirement — a numeric colour count — is table stakes across all five competitors and entirely absent here (`color_simplification` is a boolean prompt string; nothing counts the output's colours). The document's Phase 01, however, describes a classical raster tracer, which this product deliberately is not; the inventory is a requirements catalogue, not an architecture to copy.
- **Two code-level findings** from static analysis: the server's `ALLOWED_ATTRIBUTES` allow-list is defined but never applied (`backend/app/engines/svg_security.py:35`), so the exported SVG keeps attributes the client preview strips — preview and export disagree; and the generation path has no deterministic post-generation stage, so nothing measures what the product publishes.

## Exact next step (at research close)
Spike the load-bearing unknown behind the cycle 2 backlog: does a deterministic palette pass degrade model-authored geometry? Twenty existing artifacts quantized to 2, 8 and 16 colours, measuring node delta and visual delta, decides whether APP-017 is viable and whether the artifact contract is worth designing. Then commit the image-input fix separately from the xKiro work.

## Artifact-contract cycle (2026-12-02, current session)

- **Secure first:** created `modernize/2026-12-02`; committed the three previously uncommitted workstreams separately (`73598d1` xKiro, `c00c5cd` desktop image input, `6141c24` research). Master untouched at `87c5360`.
- **Baseline observed:** backend 32 tests, frontend 19 tests; no certificate, no palette guarantee, no deterministic assurance stage, no forward migration; the server's attribute allow-list was dead code while the client maintained its own. Corpus `data/vector-studio.db` had no stored SVG artifacts, so the spike used the deterministic mock provider over five synthetic references.
- **Spike settled:** 20 quantisations (5 sources × targets 2/4/6/8). Node counts, path counts and every `d` attribute were byte-identical; cost is colour shift (mean ΔE 0.1–48.1) and occasional gradient collapse. Recorded in `docs/product/VALIDATION.md`. The spike also exposed the implicit-black-fill-on-`<line>` measurement bug, now fixed and regression-tested.
- **Built:** APP-017 palette enforcement, APP-018 certificate, APP-020 server allow-list, APP-021 accessible SVG, APP-022 optimiser in the generation path, APP-024 provenance. Added `BASELINE.md`, `VALIDATION.md`, `CHANGELOG.md` and ADR-003/004/005; updated `ROADMAP.md`, `RESEARCH.md`, `docs/api.md`.
- **Observed verification:** backend **51 passed** (`pytest -q`, no warnings); frontend **24 passed**, `npm run lint` clean, `npm run build` successful. New API integration test asserts the certificate/export metadata and that a configured API key never leaves the server.
- **Not verified:** real-provider colour fidelity after enforcement, manual screen-reader check, Docker daemon and GUI launch. APP-019, APP-023 and APP-025 remain proposed.

## Exact next step (at artifact-contract close)
Run the independent review over the committed diff, then verify with a real multimodal endpoint (and the desktop GUI when available) that the certificate panel and constrained palettes behave on genuine model output. No further code change is pending from the research backlog.

## Independent review and verification cycle (2026-12-02, current session)

- **Preserved work first:** committed the uncommitted artifact-contract cycle as `fb3bc53` on `modernize/2026-12-02` after fixing two regressions found by a fresh test run: a direct SVG export crashed when no provenance block existed, and a phantom `<line>` fill made the quantiser's count disagree with the certificate.
- **Independent review (observed):** a fresh reviewer with only the diff and the cycle-2 acceptance criteria found no P0, three P1 (missing `<desc>` on exports, transparent gradient stops counted as visible palette entries, preview/export `url(...)` mismatch), one P2 (stale certificate after manual edits) and one stale-record issue. All were fixed with regression tests and committed as `c2786bc`.
- **Observed verification after fixes:** backend **59 passed** (`pytest --basetemp=.pytest-basetemp`); frontend **26 passed**, lint clean, production build successful (index chunk 232.80 kB / 71.88 kB gzip). Review details and regression locks are in `VALIDATION.md`.
- **Live HTTP verification (observed, mock provider):** project upload, constrained generation (`color_mode=max`, `color_count=3`, `optimize_preset=balanced`) and export completed over uvicorn. Certificate schema `vector-studio/artifact/1`, requested 3 / actual `after_opaque` 3, `colors.opaque == palette.after_opaque`, role/title/desc present, provenance and certificate metadata embedded, no API-key material in the export. The warning about four RGBA values is correct: one translucent tint is preserved and does not consume a target slot.
- **Live multimodal verification (blocked, not failed product test):** a real generation with `qwen/qwen3.8-omni-flash:free` returned HTTP 429 `free_token_quota_exceeded` ("You've reached today's free-model token quota"). No certificate was produced because the provider never returned output. Other free models were not tried; switching to a paid model would be a new cost and was not done. Real-provider palette fidelity remains **UNVERIFIED**.
- **Still unverified:** desktop GUI launch and screen-reader check, Docker Compose with a running daemon, and real-provider colour fidelity. APP-019, APP-023 and APP-025 remain proposed.

## Exact next step (at review close)
Wait for the free-model quota to reset (or get explicit approval to use a paid endpoint), then rerun the constrained generation against a real vision model and inspect the certificate, export metadata and palette warning. After that, exercise the Electron GUI and Docker Compose if those environments become available. No code change is pending; no publish or deploy has been attempted.

## UI/UX all-findings cycle (2026-12-02, current session)

- **User decision:** apply all 26 findings from `docs/product/UI-UX-AUDIT.md` (4 P0, 11 P1, 7 P2, 4 P3), not just P0/P1.
- **Outcome (derived):** re-audit score **85/100**, up from 53/100; open P0 **0**, open P1 **0**. Full before/after scorecard, measured OKLCH→WCAG contrast table and remaining `UNVERIFIED` items are in the audit document.
- **Committed work:** `0e00e49` (tokens/typography/favicon), `1535339` (dialog focus and shell semantics), `90a32b3` (control states and top-bar responsiveness), `593aa0c` (pane density, icons and numeric typography), `2dea490` (audit record), `1388f32` (state records), `36f10a8` (live-found narrow-width fixes), `0ba9cbc` (design-audit fixes). Branch `modernize/2026-12-02` remains clean.
- **Observed verification on the final committed tree:** frontend **26 passed**, lint clean, production build successful (index 235.59 kB / 72.73 kB gzip; CodeMirror lazy chunk 444.72 kB). Backend **59 passed** using the project uv environment with an explicit config and test path; the default shell Python had no `pytest`, and the generated `uv.lock` from the check was removed so it is not an unrequested source change.
- **Still unverified:** rendered viewports at 320/375/768/1024/1280/1536px, optical icon centering, screen-reader output, measured 60-30-10 distribution, visual diff of light/dark button states, real-provider generation, desktop GUI launch and Docker Compose.

## Exact next step (before live browser pass)
Render the UI at the six recorded viewports with a screen reader available to close the remaining audit gaps. The code changes for all 26 findings are committed and the automated suites are green; the other outstanding checks are environment-limited (real-provider quota, GUI and Docker daemon).

## Live browser verification (2026-12-02, current session)

- **Observed:** started `uvicorn` on 8000 and Vite on 5173, opened the app in real Chrome, and captured renders at browser window widths of 1536, 1280, 1024, 768 and 500 px (the CSS viewport was not separately measured). Curated screenshots are in `docs/product/live-test/`.
- **Live-found defects:** the “Vector Studio” brand wrapped at 1024px, and the Settings entry disappeared below `md`, making provider setup unreachable on narrow screens. Fixed with `whitespace-nowrap` on the brand and by keeping Settings visible while hiding the theme toggle below `sm`. Re-capture confirmed one-line brand at 1024px and a visible Settings control at 500px.
- **Observed after fixes:** no page-level horizontal overflow or clipped primary controls at the tested widths; the status bar scrolls horizontally by design. Frontend 26/26 tests, lint and production build remained clean (index 235.61 kB / 72.73 kB gzip; CodeMirror chunk 444.72 kB).
- **Still unverified:** exact 375px and 320px CSS renders (browser extension unavailable and Chrome imposes a minimum window width), screen-reader output, light/dark visual diff, 60-30-10 distribution, real-provider generation, desktop GUI launch and Docker Compose.

## Exact next step (before design-audit implementation)
Obtain a clean 375px/320px device-toolbar capture and a screen-reader session to close the last audit gaps. All code fixes, including the two live-found narrow-viewport defects, are applied; the remaining blockers are environmental (browser extension, quota, GUI and Docker daemon).

## Graphic-design audit implementation (2026-12-02, current session)

- **Implemented all five findings:** wrapping Settings action row; sidebar/hamburger breakpoint `lg` → `md`; neutral “No document” state in the Code pane; `text-h3` empty-state titles; documented duplicate type aliases.
- **Observed verification:** re-rendered the fixed Settings dialog, 1280 CSS-width shell and Code pane in Chrome. Full “Add provider” label visible, Vectorize action visible at 1280 CSS width, empty-state title visibly larger, and no XML warning on an empty buffer. Captures: `1280-settings-after-audit.png`, `1280-css-after-audit.png`, `1280-code-after-audit.png`.
- **Automated verification:** frontend **29 passed** (three new regression tests), lint clean, production build successful (index 235.62 kB / 72.74 kB gzip; CodeMirror chunk 444.80 kB).
- **Derived score:** graphic-design audit 79/100 → **86/100**, coverage 88%, no open P0 or P1 from that audit.
- **Still unverified:** exact 375px/320px CSS renders, screen-reader output, light/dark visual diff, 60-30-10 distribution, real-provider generation, desktop GUI launch and Docker Compose.

## Exact next step (before packaging)
Obtain a clean 375px/320px device-toolbar capture and a screen-reader session. All audit-driven code changes are applied and verified in the rendered states available here; the remaining blockers are environmental (browser extension, quota, GUI and Docker daemon).

## 0.2.0 desktop packaging (2026-12-03, current session)

- **Version bumped:** frontend `package.json`/lockfile and backend `pyproject.toml` are `0.2.0`; changelog updated.
- **Backend rebuilt:** `backend/runtime/vector-studio-backend.exe` rebuilt from the current source, then smoke-tested on port 8124; `/health` and `/api/v1/providers` returned 200.
- **Installer built:** `frontend/release-0.2.0/Vector Studio Setup 0.2.0.exe`, 126 MB (131,946,510 bytes), NSIS x64, ProductVersion/FileVersion `0.2.0`.
- **Observed:** installer SHA-256 `e01eee00b8951c8a4f3c6b0dda04ca81eeea2b421da96cfb38dcdf6180a45805`; signature status `NotSigned` because no certificate is configured. Packaged resources contain the rebuilt backend and current `app.asar`/`frontend-dist`.
- **Not verified:** installation on a clean machine, GUI launch from the installed app, and code signing. The installer artifact is local and ignored by git.

## Exact next step (current)
Hand over the local installer and, when a clean Windows environment is available, perform an install-and-launch smoke test. Signing requires a certificate and explicit approval; no publish or deployment has been attempted.

## Rebrand, MIT license and public release prep (2026-12-03, current session)

- **Rebrand applied:** every user-visible surface now reads **Ai_Vector_Studio** — renderer brand (TopBar, StatusBar), About dialog, PDF export default filename, `index.html` title/description, Electron `app.setName` and native About dialog, backend app name/API title/provenance generator, `package.json` metadata, `docs/electron.md` and `.env.example`. Bundled backend binary renamed `ai-vector-studio-backend`.
- **Author/license metadata:** `LICENSE` (MIT, Copyright (c) 2026 Manjay Dongol); About dialog lists author, country, license, website and copyright; Electron About dialog carries the same; installer `CompanyName` is `Manjay Dongol` and `LegalCopyright` is `Copyright © 2026 Manjay Dongol`.
- **Single version source:** `backend/app/__init__.py` defines `__version__ = "0.2.0"`, consumed by the FastAPI app and `/health`. Observed payload: `{"status":"ok","service":"ai-vector-studio","version":"0.2.0"}`; OpenAPI title `Ai_Vector_Studio API` at `0.2.0`.
- **Observed verification:** frontend **29 passed**, `tsc --noEmit` clean, production build successful (index 236.61 kB / 72.99 kB gzip; CodeMirror chunk 444.80 kB). Backend **59 passed**.
- **Installer rebuilt:** `frontend/release-ai-0.2.0/Ai_Vector_Studio Setup 0.2.0.exe`, 132,110,521 bytes (126.0 MB), SHA-256 `73636f2da8ef35b0817d0a390eb9ce4ec03ae0e18de0ec95e4a966114569b0d2`, `NotSigned`. Metadata verified: ProductName `Ai_Vector_Studio`, ProductVersion/FileVersion `0.2.0`, CompanyName `Manjay Dongol`.
- **Observed environment blocker:** packaged GUI launch is unverified. `Ai_Vector_Studio.exe` exits 0 without a window; a minimal Electron probe reproduces the same exit and reports `Node.js v20.18.0` / `MODULE_NOT_FOUND: 'electron'`, because the host sets `ELECTRON_RUN_AS_NODE=1`. The pre-rename build exits identically, so this is not a rebrand regression. Clean-machine install/launch, code signing and screen-reader output remain unverified.

## Exact next step (current)
Commit the rebrand, push `main` to `https://github.com/manjayofficial01-ui/Ai_Vector_Studio.git`, set the repository description and homepage, confirm GitHub detects the MIT license, and attach the installer to a release.

## Clean screenshots and exact-viewport verification (2026-12-03, current session)

- **Problem (observed):** every image in `docs/product/live-test/` was a whole-window capture, so each one carried the Chrome tab strip, address bar, extension row and bookmarks bar — and all of them still showed the pre-rename "Vector Studio" brand. Unsuitable for the public README.
- **Method:** served the production bundle from the backend (`VECTOR_STUDIO_STATIC_DIR=frontend/dist`, uvicorn on 8000) and drove headless Chrome through Playwright with an explicit viewport, `deviceScaleFactor: 2` and dark colour scheme, screenshotting the page only. Each frame contains a real mock generation: Sample 1 → Vectorize → wait for "Vector reconstruction complete" → dismiss toasts → capture.
- **New defect found and fixed:** the generation Mode control was `grid-cols-5` in a 240px sidebar (~44px per cell) while "Illustration" needs ~63px, so labels collided as "PrecisionIllustrationPhoto" at every width, including the hero. Now `grid-cols-3` with `truncate` + `title`; regression test added in `designAudit.test.tsx` (29 → **30** tests).
- **Evidence:** 15 clean captures — `workspace`, `code`, `settings`, `responsive`, plus exact-width `1536`, `1280`, `1024`, `1024-fixed`, `768`, `500-fixed` and the audit set `1280-*-after-audit`. The earlier filenames were overwritten in place so existing doc references still resolve.
- **Measured:** at 375×812 and 320×800 `innerWidth == documentElement.scrollWidth == body.scrollWidth`, so no page-level horizontal overflow. This closes the 320/375 `UNVERIFIED` item carried since the first live pass.
- **Still unverified:** screen-reader output, light/dark visual diff, 60-30-10 distribution, real-provider generation, desktop GUI launch and Docker Compose.

## Exact next step (current)
Commit and push the clean captures, then confirm the README renders them on GitHub.

## Automatic model discovery and sanitized settings capture (2026-12-03, current session)

- **Feature (observed):** `POST /api/v1/providers/discover-models` resolves the model catalogue behind a provider base URL. New module `app/engines/providers/discovery.py` reuses `validate_provider_url` (the generation SSRF guard), parses OpenAI-style `data` plus bare lists and `models`/`result`/`items` wrappers, de-duplicates, sorts and caps at 500 entries. Passing `provider_id` reuses the key already stored server-side so editing does not require re-entering it.
- **Credential hygiene:** upstream error text is scrubbed against the resolved key before it leaves the process, so a provider that echoes the key in a 401 body cannot surface it in the UI.
- **UI (observed):** the Model identifier field autocompletes from the catalogue via a `datalist`, fetches ~700ms after the base URL looks usable and again when the key is typed, shows “N available”, exposes a refresh control, and falls back to free text with an inline error when discovery fails.
- **Verified:** backend **70 passed** (11 new), frontend **33 passed** (3 new), typecheck and build clean. Live run against a stand-in `/v1/models` returning three entries with one duplicate produced two sorted identifiers and the “2 available” hint in a real Chrome session; the stored-key path returned the same catalogue without a key in the request body.
- **Screenshot sanitized:** `settings.png` was re-captured against an isolated database (`XKIRO_*` blanked so bootstrap does not seed) holding only “Deterministic mock” and “Offline mock”. The image contains no third-party provider names.
- **Still unverified:** discovery against a real paid provider catalogue, screen-reader output, desktop GUI launch and Docker Compose.

## Exact next step (current)
Rebuild the bundled backend and installer so the shipped app contains discovery, replace the release asset, and push.

## MCP server for local IDEs (2026-12-03, current session)

- **Feature (observed):** `app/mcp/server.py` implements MCP stdio (line-delimited JSON-RPC 2.0) with `initialize` / version negotiation, `notifications/initialized`, `ping`, `tools/list` and `tools/call`. Six tools: `list_providers`, `discover_models`, `vectorize_image`, `get_generation`, `export_svg`, `validate_svg`. No new runtime dependency; the server calls the same local FastAPI backend as the GUI.
- **Cold start:** with no `VECTOR_STUDIO_URL`, the server spawns the backend on a free port and terminates it on disconnect. Source mode launches `uvicorn`; frozen mode launches the bundled `ai-vector-studio-backend.exe` found next to its own executable.
- **Packaging:** second PyInstaller target produces `backend/runtime/ai-vector-studio-mcp.exe` (11.2 MB). `frontend/package.json` now excludes `runtime/build-mcp/**` from installer resources. `pyproject.toml` gained a `ai-vector-studio-mcp` console script and its package name was corrected to `ai-vector-studio-backend`.
- **Verified:** backend **81 passed** (11 new MCP tests), frontend **33 passed**, typecheck clean. Live stdio handshake returned the expected serverInfo and six tools; `list_providers` returned both mock providers; a malformed JSON line produced a parse error without killing the session. Cold-start autostart verified from both source and the frozen executable.
- **Docs:** `docs/mcp.md` (tool table, per-IDE config snippets, env options, example prompt, verification and limits) plus README feature bullet and MCP install section.
- **Still unverified:** frozen MCP exe launched from an actually installed copy on a clean machine, third-party IDE config schema variations, screen-reader output, desktop GUI launch and Docker Compose.

## Exact next step (previous cycle)
Rebuild the installer with both binaries, replace the release asset and checksum, and push.

## Parametric head S1 (2026-12-03, current session)

- **Mode:** build on an existing app; Stage 0B baseline re-run before code. Branch `build/2026-12-03` from clean `main` at `c709d0a`; blueprint committed first (`2f39c6b`), then APP-026 (`1957a0c`), APP-027 (`19c0eea`), APP-028 (`f757ee0`).
- **Baseline observed:** backend 81 tests (exit 0), frontend 33 tests, typecheck clean. No 3D, quaternion, projection or spline code existed.
- **Built:** pure Head Geometry Brain (APP-026), certified `/head/default` + `/head/render` endpoints reusing the artifact assurance pipeline (APP-027), Head workspace tab with pose/stylisation controls and certificate readout (APP-028). ADR-010…013; docs/api.md, README, BASELINE, VALIDATION, CHANGELOG updated; stale INV-8/ADR statuses in BRAIN-BLUEPRINT corrected.
- **Independent review:** one P0 (quaternion order), two P1 (rig-id injection/500; stale published artifact) and five P2 findings were fixed and retested. The projection-scale bug was found during the fix pass.
- **Observed verification:** backend 99 tests, frontend 35 tests, lint and build clean. Kernel render p95 1.369 ms; endpoint p95 42.5 ms on this host. Sanitizer fixed point holds for emitted SVG.
- **Not verified:** rendered-image visual check (no SVG rasteriser), real browser interaction timing, screen-reader output, desktop GUI launch, Mode A/C/D, dataset licensing.
- **Known limitation:** the browser XML serializer changes self-closing whitespace, so `certificate.size_bytes` describes API bytes, not re-serialised preview bytes.

## v0.3.0 release build (2026-12-03)

- **Observed:** version bumped to 0.3.0 in backend, MCP server, package metadata and lockfile; MCP test now derives the expected version from the constant instead of a hard-coded 0.2.0. Backend 99 and frontend 35 tests still pass.
- **Build:** `package_backend.py` rebuilt both standalone executables; `npm run electron:build -- --config.directories.output=release-0.3.0 --win nsis` produced `frontend/release-0.3.0/Ai_Vector_Studio Setup 0.3.0.exe` (144,114,378 bytes, SHA-256 `24c144f6e89dbca8e2b8fc8a6c60b0785c8bf2d850115e9db4775cde3d5e1895`). Metadata ProductVersion/FileVersion 0.3.0; unsigned because no certificate is configured.
- **Smoke:** the packaged backend answered `/health` with version 0.3.0, `/api/v1/providers`, `/head/default` and `/head/render` (digest `sha256:0e743decaa9a0ecf`, 4 colours, 183 nodes). README, `docs/electron.md` and CHANGELOG record the artifact.
- **Not verified:** clean-machine install and GUI launch; code signing.

## GitHub publication (2026-12-03)

- Pushed `build/2026-12-03` and fast-forwarded `main` to `ea37e98`; both remote refs now point at that commit. Tagged and pushed `v0.3.0`.
- Created the public release at `https://github.com/manjayofficial01-ui/Ai_Vector_Studio/releases/tag/v0.3.0` and uploaded `Ai_Vector_Studio.Setup.0.3.0.exe` (144,114,378 bytes; GitHub reports `sha256:24c144f6e89dbca8e2b8fc8a6c60b0785c8bf2d850115e9db4775cde3d5e1895`). The installer is unsigned; no clean-machine install/launch was possible in this environment.
- README download name was corrected to the uploaded asset name.

## Exact next step (previous)
Verify the v0.3.0 installer on a clean Windows machine and decide whether to fund Mode A/C or align the two SVG serializers. No code or release action is pending.

## Vector output quality fix (2026-12-04, current session)

- **Mode:** `harden` / quality fix on branch `modernize/2026-12-04` (preserving uncommitted MCP IDE setup files in the working tree).
- **Observed defect evidence:** inspected three recent user generations in `backend/data/vector-studio.db` (`gen_2bb370ece5b54512`, `gen_301836c84a4843ca`, `gen_25a447cd378e4f32`) rendered with headless Chrome alongside originals (`original.webp` 479×640, `original.jpg` 1074×1920). General VLM outputs suffered from `2048×2048` gray-127 square padding (`reference` profile), wrong `viewBox` aspect ratios (`800×800` / `800×950`), `filter="blur(...)"` strings, dot-grid `<pattern>` hacks, and ~41-path crude approximations (`pixelMae` 0.2611 / 0.3844).
- **Built:**
  - `backend/app/engines/tracer.py` + `LocalTracerProvider` (`type="local-tracer"`): pure NumPy/Pillow edge-preserving bilateral filter, opponent-space K-means quantization, scanline speckle absorption, half-edge contour tracing, staircase smoothing, and corner-preserving Catmull-Rom cubic Bezier fitting; seeded on startup via `bootstrap_builtin_providers()` and preferred by default in `frontend/src/App.tsx`.
  - `aspect` preprocessing profile in `backend/app/engines/preprocessing.py` (no gray square padding), startup upgrade for bootstrapped `xkiro-env-bootstrap` providers, and spatial/palette prompt grounding (`build_visual_guide` in `scene.py`, updated `prompting.py` and `generation.py`).
  - Frontend `SettingsDialog.tsx` and `LeftSidebar.tsx` support for `local-tracer` and `aspect` profile defaults.
- **Observed verification:** backend **110 passed** (including 6 new tests in `tests/test_tracer.py`); frontend **36 passed**, `tsc --noEmit` clean, `vite build` clean. Headless Chrome visual renders of `tracer.py` on the two real user images measured `pixelMae` 0.0291 (portrait, 510 paths, 1.06s) and 0.0301 (botanical orange, 711 paths, 0.76s). Edge cases (1×1, solid 2-color, RGBA transparent, 256×256 random noise) all passed `sanitize_svg` and `assure`.
- **Not verified:** live API re-generation against remote `xKiro` endpoints (not called during this fix pass to avoid quota usage).

## v0.3.1 release cycle (2026-12-04, current session)

- **Scope:** all working-tree changes are included — the local tracer / `aspect` profile work, MCP IDE setup presets, and today's menu-contrast, application-icon and credential fixes.
- **Observed:** version bumped to 0.3.1 in backend, MCP server, frontend package metadata, lockfile and README badge; CHANGELOG records the cycle.
- **Verified before packaging:** backend **113 passed**, frontend **37 passed**, `npm run lint` clean, `npm run build` clean.
- Mock API-key fixtures and assertions were removed from the API, assurance, model-discovery and frontend settings suites; new tests cover stored-key reuse and `.env` export.
- **Build (observed):** `package_backend.py` rebuilt both PyInstaller binaries; packaged backend answered `/health` with version `0.3.1`. `npm run electron:build -- --config.directories.output=release-0.3.1 --win nsis` produced `frontend/release-0.3.1/Ai_Vector_Studio Setup 0.3.1.exe` (145,686,523 bytes, SHA-256 `27aa37e4927b5bb49052b44e537d7f5241b090c8922322f0d125df0327534183`, unsigned). Embedded ProductVersion/FileVersion `0.3.1`; packaged backend served `/api/v1/providers` and `/` with the favicon link.
- **Not verified:** clean-machine install, GUI launch, code signing.

## GitHub publication (2026-12-04)

- Committed all working-tree changes as `a724a5d` on `modernize/2026-12-04`; pushed that branch, fast-forwarded `origin/main` from `c0fea42` to `a724a5d`, and pushed tag `v0.3.1`.
- Created the public release at `https://github.com/manjayofficial01-ui/Ai_Vector_Studio/releases/tag/v0.3.1` and uploaded `Ai_Vector_Studio.Setup.0.3.1.exe` (145,686,523 bytes). GitHub reports `sha256:27aa37e4927b5bb49052b44e537d7f5241b090c8922322f0d125df0327534183`, matching the local build. The installer is unsigned; no clean-machine install or GUI launch was possible in this environment.
- README download name and checksum were updated to the published asset.

## Exact next step (current)
Verify the v0.3.1 installer on a clean Windows machine, including the window/taskbar icon and native menu contrast in both themes. Code signing remains unfunded/UNVERIFIED.

## Review-driven hardening cycle (2026-12-05, current session)

- **Mode:** `harden` / `modernize` on branch `harden/2026-12-05`, created from `15c8d5a`. No push/publish performed.
- **Source:** full 20-page external review PDF distilled into `docs/product/REVIEW-DISTILLATION-2026-12-05.md` with coverage ledger, Importance Scores, mandatory overlays and four evidence lanes. All 16 defect claims were independently verified against source; three review nuances corrected (S1 surface, S2 Pillow guard, S3 status codes).
- **Baseline:** `docs/product/BASELINE-2026-12-05.md` — backend 124 passed, frontend 51 passed, typecheck clean.
- **Implemented:** S1, S2, S3, S4, S5, S7, S8, S9, S10, S12, S13, S14; S15 clarified as escaped-`url()` matcher with comment. Added undo/redo + autosave + revision routes and server-side SVGZ/PDF/EPS/DXF exports.
- **Observed verification:** backend **137 passed**; frontend **55 passed**; `tsc --noEmit` clean; `vite build` clean. Export smoke test decodes real `%PDF-`, `%!PS-Adobe`, gzip and DXF SECTION payloads.
- **Deferred with evidence:** S6 (DNS TOCTOU remains; TLS blocks obvious exploit), S11 (per-delta SQLite commits remain), batch/CLI/scoped keys, offline model, spot colours/preflight, centreline, benchmark.
- **Exact next step:** independently review the diff, then decide whether to bump version/package a new installer and push the branch. Both are external/irreversible actions requiring explicit fresh approval.
