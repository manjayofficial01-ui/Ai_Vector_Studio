# Changelog — cycle 2 (artifact contract)

## 2026-12-05 — v0.3.3: security hardening, edit durability and production export

**Fixed**

- Sanitiser reference-chain walk is iterative with a 64-hop cap, so deep `<use>` chains no longer raise `RecursionError`/HTTP 500 (review S1).
- Image ingestion checks dimensions, frame count and EXIF-swapped edges from the header before decode, catching decompression bombs without a 400 MB allocation (S2).
- API token middleware, per-launch desktop token, SSE token query, JSON body cap, source-header cleanup and loopback-only compose publication (S3, S12, S10).
- Provider keys are Fernet-encrypted at rest with a 0600 data key and legacy rows are migrated on startup (S5).
- Documented generation deadline and response-byte limits are now enforced in the take loop; path-command limit is cumulative and rejects instead of stripping (S4).
- Electron denies renderer popups, validates navigation origin and refuses permission requests (S7).
- Job registries are retired to a small LRU and concurrent generations are capped with 429 + `Retry-After` (S8/S9).
- Duplicate-id remapping and compact-export whitespace preservation (S13/S14); clarified the escaped-`url()` regex (S15).

**Added**

- Undo/redo for structural SVG edits (100 snapshots, 300 ms coalescing, Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z), debounced autosave and server-side revision list/restore routes.
- Server-side vector exports: SVGZ, true vector PDF, EPS and DXF with millimetre/device scaling and one DXF layer per colour.

**Deferred**

- IP-pinned SSRF guard (S6), batched streamed event writes (S11), batch/CLI/scoped API keys, offline model runtime, spot colours/preflight, centreline and quality benchmark.

### Bug Hunter follow-up (sealed `4759199`)

- SSE query tokens are now URL-decoded before comparison, so `API_TOKEN` values containing `+`, `/` or `=` work with `EventSource`.
- Autosave writes are serialized through one queue; a slow earlier PATCH can no longer overwrite a newer edit, and late responses cannot repaint save state after a reset.
- Removed the dead print-window `exportPdf` helper after the server-side vector PDF export replaced its only caller.
- Docker Compose now binds the frontend to loopback by default, so the tokenless trusted-proxy path is not published on every host interface.

## 2026-12-04 — v0.3.2: layer controls, vectorization parity, and geometry/palette assurance

**Fixed**

- Layer visibility and drag-and-drop: style- and attribute-aware visibility in `editor.ts` and `semantic.py`, synchronous `buildSceneTree` updates on edit/stream completion, dimmed/strikethrough hidden rows in `RightSidebar.tsx`, and reliable cross-parent/group-nesting layer drag-and-drop.

**Added**

- 2026 competitive vectorization controls across `GenerationSettings`, `prompting.py`, `tracer.py`, `mcp/server.py`, and `LeftSidebar.tsx`/`RightSidebar.tsx` (`shape_density`, `color_variety`, `curve_policy`, `line_fit_tolerance`, `seam_fill`, `shape_stacking`, `group_by`, `output_mode`, `monochrome_threshold`, `snap_to_axis`, `target_palette`, `palette_tolerance`, `palette_remap`).
- Deterministic geometry cleanup passes in `backend/app/engines/geometry.py` (`close_seams`, `snap_to_axis`, `merge_duplicates`, `normalize_viewbox`, `regroup`) wired into `assurance.py`.
- Deterministic `enforce_output_mode` (grayscale/monochrome) and `enforce_brand_palette` (brand-palette snapping + A→B remap) in `backend/app/engines/palette.py`.
- CIEDE2000 ΔE reporting in `artifact.py`/`assurance.py`, multi-scale SSIM + Sobel edge fidelity metrics in `fidelity.py`, and ARIA/WCAG SVG accessibility hardening in `accessibility.py`.

## 2026-12-04 — v0.3.1: desktop polish and credential reliability

**Fixed**

- Menu contrast: export dropdown, tab strip, provider list and secondary buttons now use a dedicated hover token instead of a hover color identical to the menu background (and an invalid Tailwind class that generated no rule). Native dropdown options get explicit theme colors, the missing `--border` alias is defined, and Electron's native menu follows the active app theme.
- Application icon: `BrowserWindow` now receives `frontend/assets/icon.ico` (`.png` on macOS/Linux), Windows sets an AppUserModelID for taskbar grouping, and electron-builder packages the icon resources and mac/Linux icon targets.
- AI model credentials: Test connection now reuses the stored key or `api_key_env` reference when the field is blank; `.env`-backed `XKIRO_API_KEY` is exported for `os.getenv` resolution; settings shows the masked key or env reference, allows clearing a stored key, and no longer reports a fake "Saved provider" test result.
- Removed the obsolete mock API-key test fixtures/assertions from the API, assurance, discovery and frontend settings suites.

**Added**

- `backend/app/engines/tracer.py` and `LocalTracerProvider` with an offline cubic-Bézier tracer, `aspect` preprocessing, and seeded default provider selection (previously uncommitted work included in this release).
- MCP IDE configuration presets in `mcp-config/`, `backend/configure_mcp.py`, `docs/mcp-ide-setup.md` and ADR-014.

**Verified**

- Backend **113 tests**, frontend **37 tests**, `tsc --noEmit` clean, `vite build` clean.
- Release build: `frontend/release-0.3.1/Ai_Vector_Studio Setup 0.3.1.exe` (145,686,523 bytes, SHA-256 `27aa37e4927b5bb49052b44e537d7f5241b090c8922322f0d125df0327534183`, unsigned). Packaged `/health` reported version `0.3.1`, `/api/v1/providers` answered, and `/` served the frontend with its favicon. Recorded in `docs/electron.md` and `README.md`.
- Not verified: clean-machine install, GUI launch, code signing.

## 2026-12-03 — v0.3.0: parametric head engine, slice S1

**Added**

- `docs/product/PARAMETRIC-HEAD-BRAIN-BLUEPRINT.md` — evidence-labelled Brain-first architecture for the supplied parametric head specification; ADR-010…013 record the kernel, φ, topology and no-inference decisions.
- `backend/app/engines/parametric/` — pure `HeadRigV1` contract, canonical landmark registry, deterministic morphs, quaternion rotation, perspective/orthographic projection, centripetal Catmull–Rom → cubic Bézier conversion and fixed-format SVG emission. No host, transport, storage, clock or random imports.
- `GET /api/v1/head/default` and `POST /api/v1/head/render` — the server-owned canonical rig and a certified render that reuses the existing assurance pipeline, creates no generation row and touches no provider.
- A fifth **Head** workspace tab with keyboard-labelled pose/stylisation controls and a measured certificate readout; editing a rig invalidates the published artifact.

**Fixed during independent review**

- Reversed quaternion components that rendered the default head upside down.
- Unescaped rig ids (attribute injection / 500) and a camera-inside-rig path that could escape as 500 instead of 422.
- Stale preview/export state after a rig edit.
- Non-continuous closed contours; the spline converter now uses true centripetal knot spacing.
- A projection-scale error that made the default head ~43 px tall in a 1000 px canvas, and a dead focal-length field.

**Verified**

- Backend 81 → **99 tests**, frontend 33 → **35 tests**, `npm run lint` and `npm run build` clean.
- Kernel render p95 1.369 ms; certified endpoint p95 42.5 ms on this host (local measurement, not production hardware).
- `docs/api.md`, `docs/product/VALIDATION.md`, `README.md` and the stale INV-8/ADR statuses in `BRAIN-BLUEPRINT.md` updated.
- Release build: PyInstaller backend and MCP binaries rebuilt, then `frontend/release-0.3.0/Ai_Vector_Studio Setup 0.3.0.exe` (144,114,378 bytes, SHA-256 `24c144f6e89dbca8e2b8fc8a6c60b0785c8bf2d850115e9db4775cde3d5e1895`, unsigned). Packaged `/health` reported version `0.3.0` and the certified head endpoint returned a measured certificate.

**Unverified / deferred:** rendered-image visual check, browser interaction timing, screen-reader output, guide snapping (Mode A), critique (Mode C), Asaro shading, φ calipers, 60 FPS mannequin, rig persistence, dataset licensing review.

## 2026-12-03 — MCP server for local IDEs

**Added**

- `app/mcp/server.py` — a dependency-free MCP stdio server (newline-delimited JSON-RPC 2.0) exposing six tools: `list_providers`, `discover_models`, `vectorize_image`, `get_generation`, `export_svg`, `validate_svg`. It talks to the same local FastAPI backend as the GUI, so projects, providers and generations are shared.
- `backend/mcp_server.py` launcher plus a `ai-vector-studio-mcp` console script in `pyproject.toml`.
- `backend/mcp_entry.py` and a second PyInstaller target, producing `runtime/ai-vector-studio-mcp.exe` (11.2 MB), so Windows installer users can connect an IDE without installing Python.
- Autostart: if the app is not running, the server starts the backend on a free loopback port and stops it on disconnect. Source mode spawns `uvicorn`; frozen mode spawns the bundled `ai-vector-studio-backend.exe`. `VECTOR_STUDIO_URL` and `VECTOR_STUDIO_AUTOSTART` override this.
- `docs/mcp.md` — tool reference, config snippets for Claude Desktop / Cursor / VS Code / Windsurf / WorkBuddy, environment options and an example prompt. README gained a MCP feature bullet, install section and verification counts.

**Changed**

- `backend/pyproject.toml` package name corrected to `ai-vector-studio-backend`.
- `frontend/package.json` excludes `runtime/build-mcp/**` from the installer's extra resources.
- Tool-level failures return MCP `isError` content rather than JSON-RPC transport errors; credentials are never returned and upstream error text remains scrubbed.

**Verified**

- Backend 70 → **81 tests** (11 MCP protocol/tool tests), frontend **33**, typecheck clean.
- Live stdio probe: `initialize` → `2024-11-05` / `ai-vector-studio 0.2.0`, `tools/list` → 6 tools, `list_providers` returned both mock providers.
- Cold-start probe with no `VECTOR_STUDIO_URL`: server spawned a backend, waited for `/health`, served the tool, terminated the child.
- Frozen `ai-vector-studio-mcp.exe` verified over stdio both against a running backend and with autostart spawning the bundled backend.

**Unverified:** launching the frozen MCP exe from an installed copy on a clean machine; exact config schemas of third-party IDE clients.

## 2026-12-03 — automatic model discovery

**Added**

- `POST /api/v1/providers/discover-models` returns the models a provider base URL advertises. It accepts a base URL plus key, or a `provider_id` so editing reuses the key already stored server-side instead of asking for it again.
- The Model identifier field now autocompletes from that catalogue. It fetches automatically ~700ms after the base URL looks usable (and again when the key is typed), exposes a refresh control, shows how many models are available, and keeps free-text entry for endpoints that do not implement `/models`.
- `app/engines/providers/discovery.py` owns the probe: the existing SSRF guard, an OpenAI-style catalogue parser that also accepts bare lists and `models`/`result`/`items` wrappers, de-duplication, sorting and a 500-model cap.

**Security**

- The resolved credential is scrubbed from any upstream error text before it reaches the browser, so a provider that echoes the key in a 401 body cannot leak it into the UI.
- Discovery is subject to the same URL rules as generation: `http` is refused for remote hosts and loopback/private addresses require `ALLOW_LOCAL_PROVIDERS=true`.

**Verified**

- Backend 59 → **70 tests**, including catalogue parsing, de-duplication, upstream error scrubbing, connection failure, empty catalogue, mock short-circuit, plain-HTTP rejection and the endpoint contract.
- Frontend 30 → **33 tests**, covering auto-fetch after a base URL is entered, the failure path keeping manual entry usable, and no probe for mock providers.
- Live check: a stand-in `/v1/models` endpoint returned three entries (one duplicate) and the UI listed two sorted, de-duplicated identifiers with the “2 available” hint.
- The settings screenshot was re-captured against an isolated database seeded with mock providers only, so no third-party provider names appear in the public README.

## 2026-12-03 — clean screenshots and generation-mode label fix

**Fixed**

- The five-segment generation Mode control was a `grid-cols-5` row inside a 240px sidebar, so each cell was ~44px while “Illustration” needs ~63px at the `micro` tier. The labels collided as “PrecisionIllustrationPhoto” at every width. The group now wraps to `grid-cols-3`, each button truncates and exposes a `title`, and `designAudit.test.tsx` asserts the column count, the truncation class and the tooltip. Frontend tests 29 → 30.

**Changed**

- Every screenshot in `docs/product/live-test/` was re-captured from a scripted headless Chrome at an explicit viewport instead of a whole desktop window. The images no longer contain the Chrome tab strip, address bar, extension row or bookmarks bar, and no longer show the pre-rename brand.
- Captures are now made against the production bundle served by the backend, with a real mock generation in the frame: Sample 1 loaded, Vectorize run, completion awaited and the toast stack dismissed before the shutter.
- README uses the new `workspace.png`, `settings.png`, `code.png` and `responsive.png`; the earlier audit filenames were overwritten in place so existing evidence references still resolve.

**Verified**

- Exact viewport widths now measured: 1440×900, 768×1024, 375×812 and 320×800. At 375 and 320 `innerWidth`, `documentElement.scrollWidth` and `body.scrollWidth` all match, so there is no page-level horizontal overflow. This closes the 320/375 `UNVERIFIED` item.
- Frontend 30 tests passing, typecheck clean, production build successful.

## 2026-12-03 — rebrand to Ai_Vector_Studio, MIT license, public release

**Added**

- `LICENSE` — MIT, Copyright (c) 2026 Manjay Dongol.
- Author and license block in the in-app About dialog: author, country, license, website and copyright line.
- Author, country, license and website in the Electron native About dialog.
- `README.md` rewritten for public release: badges, hero and per-panel screenshots, full feature list, Windows installer steps with checksum, source install, Docker, configuration, desktop build, tech stack, verification status and author/license.
- `__version__ = "0.2.0"` in `backend/app/__init__.py`, consumed by the FastAPI app and `/health` so the version has one source.

**Changed**

- Application renamed from the working title to **Ai_Vector_Studio** across the renderer, Electron shell, backend, package metadata, docs and `.env.example`.
- `package.json`: name `ai-vector-studio`, author object, `license: MIT`, repository and homepage URLs, `productName`, `appId`, `copyright` and a 302-character description.
- Bundled backend binary renamed `vector-studio-backend` → `ai-vector-studio-backend` in `package_backend.py` and `electron/main.cjs`.
- `/health` now reports `{"status":"ok","service":"ai-vector-studio","version":"0.2.0"}`; the OpenAPI title reads `Ai_Vector_Studio API`.
- PDF export default filename and the Electron user-data directory follow the new name.

**Verified**

- Frontend: 29 tests passing, `tsc --noEmit` clean, production build successful.
- Backend: 59 tests passing; rebuilt executable answers `/health` and `/api/v1/providers`.
- Installer `Ai_Vector_Studio Setup 0.2.0.exe` — 126.0 MB, SHA-256 `73636f2da8ef35b0817d0a390eb9ce4ec03ae0e18de0ec95e4a966114569b0d2`, metadata ProductName `Ai_Vector_Studio` / ProductVersion `0.2.0` / CompanyName `Manjay Dongol`, unsigned.
- Packaged GUI launch remains **unverified**: the build host sets `ELECTRON_RUN_AS_NODE=1`, so Electron binaries execute as Node and exit without a window. The pre-rename build behaves identically.

## 2026-12-03 — 0.2.0 desktop build

**Added**

- Windows NSIS installer target for the current Electron shell.
- Three graphic-design regression tests covering empty-state hierarchy, neutral empty Code state and wrapped Settings actions.

**Changed**

- Rebuilt the UI around the 0.2.0 token and typography system: 16px body, six-step type scale, tinted OKLCH neutrals, semantic control borders and a tinted focus ring.
- Responsive shell: sidebar and Vectorize action appear from `md`; Settings remains reachable at narrow widths; tab labels collapse to icons; drawer scrims close the mobile panels.
- Accessibility and interaction: dialog focus trap/restore, tab ARIA semantics, keyboard export menu, visible model-select focus, two-step provider deletion and larger icon hit areas.
- Design-audit follow-up: wrapped Settings action row, neutral “No document” Code state and 20px empty-state titles.

**Verified**

- Frontend: 29 tests passing, lint clean, production build successful.
- Backend: 59 tests passing.
- Browser renders inspected at 1536/1280/1024/768/500px window widths; fixes re-rendered in Chrome.

## 2026-12-02 — APP-017, APP-018, APP-020, APP-021, APP-022, APP-024

**Added**

- Deterministic palette enforcement (`color_mode`, `color_count`, `count_transparency`) with weighted CIELAB median cut and Lloyd refinement. Geometry is never rewritten; merges, ΔE, gradient collapses and divergence are reported. Spike record: `VALIDATION.md`.
- Artifact certificate (`vector-studio/artifact/1`) measured on the final published bytes: colours, geometry, effects, true-vector status, optimisation, palette, reference fidelity, warnings. Stored on the generation, emitted in SSE, shown in the studio and embedded on full SVG exports.
- Optimiser runs inside the generation path under `optimize_preset`, defaulting to `none` so existing model bytes are unchanged.
- Accessible SVG semantics (`role="img"`, `<title>`, `<desc>`) on generated and exported documents, with a user opt-out.
- Server-authoritative SVG attribute allow-list; a Python test parses the client list and asserts it is a subset of the server's. Sanitisation is a fixed point.
- Server-authored provenance on export: generation id, provider id/type, model id, mode and a settings digest. Credentials are excluded by an allow-list and asserted absent by tests. Lean export profiles strip inherited metadata.
- Frontend artifact-contract controls in Advanced settings and a measured certificate panel in the right sidebar; exports pass `generation_id` so provenance cannot be client-forged.

**Fixed**

- Implicit black fill on `<line>` was counted as a visible palette colour by the measurer and was a target key for the quantiser. Lines have no fillable area; both paths now ignore it.
- The certificate's `schema` field shadowed a Pydantic base attribute; it is serialized as `schema` via an alias while the Python attribute is `schema_version`.
- `assure()` computed reference fidelity and then overwrote it with `None`; an explicit report now wins, otherwise the measured report is kept.
- `svg-compact` inherited provenance metadata from a generated document despite being a lean profile; lean profiles now strip metadata before export.

**Fixed after independent review**

- Direct SVG exports with no provenance crashed while attaching the certificate; the certificate block now has its own slot in every export.
- Fully transparent gradient stops and an implicit black fill on `<line>` could enter the quantiser's palette even though the measurer ignored them; both paths now count the same visible colours.
- Exported SVGs could omit `<desc>` (and `svg-browser` removed an existing one); every profile now publishes role, title and description, while lean profiles still strip metadata blocks.
- The browser preview kept external `url(...)` paint targets that the server stripped on export; the preview boundary now mirrors the server's local-fragment-only rule.
- Manually editing the SVG left the certificate panel showing counts from the pre-edit generation; the certificate is invalidated on edit and reattached only when the next generation completes.

**Verified**

- Backend: 59 tests passing (`pytest --basetemp=.pytest-basetemp`), no warnings.
- Frontend: 26 tests passing, `npm run lint` clean, `npm run build` successful (index chunk 232.80 kB / 71.88 kB gzip; CodeMirror lazy chunk 444.72 kB).
- Independent review of the committed cycle found no P0 and three P1, one P2 and one stale-record issue; all were fixed with regression tests.
- Spike: 20 quantisations over five generated artifacts; nodes, paths and `d` attributes identical in every run.

**Not covered by this cycle**

- APP-019 undo/redo, APP-023 reference-assets port, APP-025 full benchmark harness remain proposed.
- Manual screen-reader verification of accessible SVG, real-provider colour fidelity after enforcement, Docker/GUI verification: not exercised in this session.
