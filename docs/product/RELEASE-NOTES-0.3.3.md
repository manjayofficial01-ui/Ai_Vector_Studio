# Ai_Vector_Studio v0.3.3

Security hardening, edit durability and production export.

## Highlights

- **API boundary:** bearer-token authentication, a per-launch desktop token delivered through the isolated preload bridge, SSE token support, JSON body limits and loopback-only default Compose publication.
- **Data protection:** provider keys are encrypted at rest with Fernet; legacy plaintext rows are migrated on startup.
- **SVG and upload hardening:** iterative reference-chain traversal with a depth cap, cumulative path-command limits, duplicate-id remapping, and header-first image dimension/frame/EXIF checks before decode.
- **Edit durability:** undo/redo for structural edits, debounced autosave with serialized writes, immutable server revisions and revision restore.
- **Production exports:** SVGZ, true vector PDF, EPS and DXF (CAD/laser) generated server-side from the sanitised SVG.
- **Job controls:** bounded job registries, a concurrent-generation cap with `429 + Retry-After`, and enforced generation deadline/response-size limits.
- **Desktop hardening:** renderer popups denied, navigation origin validated, and permission requests denied by default.
- **Bug Hunter follow-up:** URL-decoded SSE tokens, serialized autosave ordering, loopback-only default Compose frontend, and removal of the dead print-window PDF helper.

## Verified

- Backend: **138 tests passed**.
- Frontend: **56 tests passed**; TypeScript typecheck and production build clean.
- Packaged backend `/health` reports `0.3.3`; bundled frontend serves at `/`.
- Packaged exports verified for SVGZ, PDF, EPS and DXF.
- Packaged provider-key write verified as `enc:v1:` with no plaintext in SQLite.
- Electron executable metadata reports `0.3.3`; `app.asar` package version is `0.3.3`.

## Installer

- `Ai_Vector_Studio.Setup.0.3.3.exe` — 160,571,317 bytes, unsigned.
- SHA-256: `b76fb3ded1f2f7627ef4f5d3493f30875c1a8d19ab0e3a8e0398cd60b74c7c42`

## Not verified in this release

- Real-provider generation, clean-machine install/launch, code signing, screen-reader output and Docker runtime.
- The Electron clipboard-permission edge case remains a documented decision item; no packaged runtime check was performed.
