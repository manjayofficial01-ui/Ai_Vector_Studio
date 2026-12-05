# Limitations and honest status

## Verified in this build

- 138 backend tests pass (Dec 2026), including upload → preprocessing → mock generation → SSE streaming → validation → replay → export plus provider-adapter, event-race, security-hardening and revision-regression cases.
- 56 frontend tests pass (Dec 2026), covering incremental parsing, safe preview, editor operations, replay reconstruction, notifications, edit history, autosave ordering, API auth headers and upload pre-flight validation.
- Image input was verified end-to-end in the packaged desktop app: native dialog, drag & drop and clipboard paste all upload and preview an image, and the same paths were exercised against the packaged build.
- Frontend typecheck and production build pass.
- Unsafe SVG (scripts, event handlers, external references, raster embedding, DTD/entities) is rejected or removed by the server-side boundary and by the preview sanitizer.
- The **OpenAI-compatible adapter** was exercised against live xKiro endpoints. Three vision chat models produced validated SVG through the real API with streamed deltas, replay and export.

## Implemented but not tested against a live service

- **Native image-to-SVG adapter** — written against the documented minimal prompt format, not exercised against the real model server.
- **Vector PDF/EPS/DXF** — generated server-side from the sanitised SVG. Geometry is preserved, but font/text handling and print-shop separations still need a real shop proof; spot colours and preflight are not shipped.
- **WebM export** — implemented with `MediaRecorder` and capability detection; codec behaviour varies by browser and was not verified in an automated browser session.

## Deliberately partial

- **AI scene planning** — a deterministic, observable scene plan from image statistics always runs. A provider-driven structured pass replaces it only when the provider declares `structured_output`; no private chain-of-thought is requested or stored.
- **AI repair and refinement** — syntax repair is implemented deterministically. Optional model-driven patch generation is described in the architecture but not wired into the generation loop.
- **Advanced preprocessing details** — high-resolution detail crop is exposed as a setting but is not applied by the current preprocessing engine; the global scene coordinate system is preserved without tiling.
- **OIDC/multi-user auth and PostgreSQL** — documented upgrade paths, not shipped. The shipped control is a bearer token: per-launch in the desktop app, `API_TOKEN` for hosted deployments. Scoped API keys, teams and SSO are not implemented.
- **DNS rebinding on provider URLs** — the SSRF guard resolves and screens every A/AAAA record, but the URL is not IP-pinned; a second lookup at connect time remains a TOCTOU weakness (review S6). TLS hostname verification currently blocks the obvious exploit.
- **Streamed event writes** — each SSE delta still commits its own SQLite transaction (review S11); replay fidelity is unaffected, but high-volume throughput is not optimised.
- **Optimization comparison** — byte counts and structural changes are shown; pixel-level before/after comparison of optimization is available through the Compare tab but is not automatic.

## Product limits

- No model weights are bundled and no inference speed is claimed. The reference README reports >10k-token output for its specialized model; this build makes no equivalent claim for replacement models.
- Photographs are reconstructed as intentional vector illustrations, not pixel-perfect copies. Fidelity metrics (SSIM, edge, color, pixel difference) are descriptive diagnostics and are explicitly not presented as a semantic accuracy percentage.
- Rendering may differ across browsers, Inkscape, Illustrator and Figma. The app does not promise identical output.
- Replay records genuine stream deltas and checkpoints, but stores no full raster snapshot per token.
- The event broker is in-process; multi-worker deployment needs Redis-backed streams (same wire format).

## Known implementation details

- Initial frontend bundle is ~224 KB gzipped ~69 KB; CodeMirror loads only when the Code tab is opened.
- Preview rendering uses `<img src="data:image/svg+xml,…">`, which isolates SVG from the main DOM in addition to the allow-list sanitizer.
- The canonical generation buffer is never appended with temporary closing tags; those exist only in the preview string.
- Raw generation output is retained for debugging and is always treated as untrusted.
