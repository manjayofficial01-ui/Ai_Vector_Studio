# Bug Hunter Report: Ai_Vector_Studio

## Project Profile

- **Stack:** FastAPI + SQLite backend; React 18 + TypeScript + Vite frontend; Electron 33 desktop shell; nginx/Docker deployment profile.
- **Entry points:** `backend/app/main.py`, `frontend/src/main.tsx`, `frontend/electron/main.cjs`, `frontend/nginx.conf`.
- **Sealed revision:** `4759199ec6b0eed74d11a8c7a0750c12b5447be9` compared with parent `15c8d5a20654909d7500216f03c84c7eadfe9699` (merge-base: `15c8d5a`). Sealed diff hash: `121e3fcd9562dea97f24a348142c7f28aa309ea5`.
- **Fix commits:** `05fcec7` (SSE token decoding, autosave ordering, dead-code removal, docs) and `56a9b14` (Compose loopback default). No push, release, installer rebuild or deployment was performed.
- **Baseline:** backend 137 passed; frontend 55 passed; `tsc --noEmit` clean; production build clean.
- **Tools available:** pytest, Vitest, TypeScript, Vite, `node --check`, git.
- **Tools unavailable:** `ruff`, `bandit`, `pip-audit`, `eslint`, Docker/Compose. Manual review replaced the missing Python/JS analyzers; Docker configuration was inspected but not executed.

## Summary

| Severity | Count | Fixed | Needs decision |
|---|---:|---:|---:|
| Critical | 0 | 0 | 0 |
| High | 0 | 0 | 0 |
| Medium | 3 | 3 | 0 |
| Low | 2 | 1 | 1 |
| **Total** | **5** | **4** | **1** |

**Coverage:** 41 selected files / 41 reviewed / 0 skipped / 0 blocked.

**Before → after:** backend 137 → **138 passed**; frontend 55 → **56 passed**; typecheck, production build and `node --check` remain clean. Two pre-existing test warnings remain unchanged: jsdom has no canvas implementation, and one React `act(...)` warning in model discovery.

## Coverage Ledger

| Path | Status | Reason | Rule | Group | Evidence |
|---|---|---|---|---|---|
| `backend/app/config.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/core/errors.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/core/jobs.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/core/secrets.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/core/security.py` | reviewed | — | python-default | G1 | EV-02, BH-01 |
| `backend/app/main.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/models/schemas.py` | reviewed | — | python-default | G1 | EV-02 |
| `backend/app/api/v1.py` | reviewed | — | python-default | G2 | EV-03, BH-02 |
| `backend/app/db/repository.py` | reviewed | — | python-default | G2 | EV-03 |
| `backend/app/engines/exporting.py` | reviewed | — | python-default | G2 | EV-03 |
| `backend/app/engines/generation.py` | reviewed | — | python-default | G2 | EV-03 |
| `backend/app/engines/ingestion.py` | reviewed | — | python-default | G2 | EV-03 |
| `backend/app/engines/svg_security.py` | reviewed | — | python-default | G2 | EV-03 |
| `backend/tests/conftest.py` | reviewed | — | python-default | G3 | EV-03 |
| `backend/tests/test_security_hardening.py` | reviewed | — | python-default | G3 | EV-03, BH-01 |
| `frontend/src/api/client.ts` | reviewed | — | ts-default | G4 | EV-04 |
| `frontend/src/api/stream.ts` | reviewed | — | ts-default | G4 | EV-04, BH-01 |
| `frontend/src/engines/export.ts` | reviewed | — | ts-default | G4 | EV-04, BH-03 |
| `frontend/src/desktop.d.ts` | reviewed | — | ts-default | G4 | EV-04 |
| `frontend/src/tests/apiAuth.test.ts` | reviewed | — | ts-default | G4 | EV-04 |
| `frontend/src/App.tsx` | reviewed | — | ts-default | G5 | EV-05 |
| `frontend/src/components/CodePane.tsx` | reviewed | — | ts-default | G5 | EV-05 |
| `frontend/src/components/TopBar.tsx` | reviewed | — | ts-default | G5 | EV-05, BH-03 |
| `frontend/src/store/history.ts` | reviewed | — | ts-default | G5 | EV-05 |
| `frontend/src/store/useStudio.ts` | reviewed | — | ts-default | G5 | EV-05, BH-02 |
| `frontend/src/tests/history.test.ts` | reviewed | — | ts-default | G5 | EV-05 |
| `frontend/electron/main.cjs` | reviewed | — | js-default | G6 | EV-06, BH-04 |
| `frontend/electron/preload.cjs` | reviewed | — | js-default | G6 | EV-06 |
| `frontend/nginx.conf` | reviewed | — | infra-default | G6 | EV-06 |
| `docker-compose.yml` | reviewed | — | infra-default | G6 | EV-06, BH-05 |
| `.env.example` | reviewed | — | config-default | G6 | EV-06 |
| `backend/pyproject.toml` | reviewed | — | config-default | G6 | EV-06 |
| `README.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/api.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/limitations.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/APPROVALS.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/BASELINE-2026-12-05.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/CHANGELOG.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/PROGRESS.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/REVIEW-DISTILLATION-2026-12-05.md` | reviewed | — | docs-default | G7 | EV-07 |
| `docs/product/VALIDATION.md` | reviewed | — | docs-default | G7 | EV-07 |

## Findings

### [BH-01] SSE query token is compared without URL-decoding | Medium | Confirmed | Security | Fixed
- **Location:** `backend/app/core/security.py:125-131` (sealed revision).
- **Evidence binding:** sealed lines `127-131` read the raw query pair: `query_token = part[6:]` after `query.split("&")`.
- **Problem:** `frontend/src/api/stream.ts` builds the SSE URL with `URLSearchParams`, which percent-encodes reserved characters. An `API_TOKEN` such as `team+token/with=chars` arrives as `team%2Btoken%2Fwith%3Dchars`; the backend compared the encoded form and returned 401. REST calls worked because they use the `Authorization` header.
- **Evidence:** regression `test_sse_query_token_is_url_decoded` failed before the fix with `assert 401 == 404` and passes after it.
- **Fix:** parse the query with `urllib.parse.parse_qs(..., keep_blank_values=True)` so the token is decoded exactly once. `parse_qs` also handles repeated parameters and avoids hand-written splitting.
- **Verification:** `tests/test_security_hardening.py -k sse_query_token` → 2 passed; full backend suite → 138 passed.
- **Related:** checked `frontend/src/api/stream.ts`, `client.ts` and the existing SSE auth test for the same encoding assumption.

### [BH-02] Overlapping autosaves can persist stale SVG content | Medium | Confirmed | Data integrity | Fixed
- **Location:** `frontend/src/store/useStudio.ts:192-210` (sealed revision); `backend/app/api/v1.py:313-332`.
- **Evidence binding:** `scheduleAutosave` cleared only the pending timer, then called `void saveDocument(svg)`; `saveDocument` started a PATCH immediately. The backend creates a revision and updates the generation in separate statements.
- **Problem:** if save A is slow and save B starts 1.5 s later, A can finish after B and overwrite `generation.svg` with older content. Revisions can also be listed in the opposite order from the edits. A late response after `resetGeneration` could repaint `saveState` for the old generation.
- **Evidence:** new `frontend/src/tests/autosave.test.ts` failed before the fix with `expected saveSvg to be called 1 times, but got 2`; it passes after serialization.
- **Fix:** one `autosaveChain` queue serializes PATCHes; a pending timer is cancelled and resolved when a newer edit supersedes it; `persistSvg` checks the generation id before setting `saving/saved/error`; `saveEdits()` uses the same queue with zero delay.
- **Verification:** `src/tests/autosave.test.ts` → 1 passed; full frontend suite → 56 passed; typecheck/build clean.
- **Related:** checked `saveEdits`, `resetGeneration`, undo/redo and code-pane edits. All now use the same queue or explicitly cancel pending work.

### [BH-03] Dead print-window PDF helper remains after server-side PDF export | Low | Confirmed | Dead code | Fixed
- **Location:** `frontend/src/engines/export.ts:133-149` (sealed revision).
- **Evidence binding:** the only caller was removed from `TopBar.tsx` in this commit; `grep -R exportPdf` found the definition plus a historical research CSV entry, with no live import.
- **Problem:** dead exported code that opens a browser window and calls `print()` contradicts the new true-vector PDF path and could be reintroduced by mistake.
- **Evidence:** repository-wide text search; `TopBar.tsx` now imports `downloadExportResult`, not `exportPdf`.
- **Fix:** removed the function. `svgToDataUrl` remains because rasterization and WebM replay still use it.
- **Verification:** `tsc --noEmit`, `vite build` and full frontend tests pass.
- **Related:** the historical `docs/research/evidence/inventory-gap.csv` row was intentionally left unchanged; it records the pre-fix finding, not current code.

### [BH-04] Blanket Electron permission denial may block clipboard writes | Low | Likely | Compatibility / security posture | Needs decision
- **Location:** `frontend/electron/main.cjs:417-419` (sealed and current).
- **Evidence binding:** `session.defaultSession.setPermissionRequestHandler((_webContents, _permission, callback) => callback(false))`.
- **Problem:** Electron documents `clipboard-sanitized-write` as a permission type. The renderer's `copyText()` prefers `navigator.clipboard.writeText()`. On platforms or focus states that issue a permission request instead of an automatic user-gesture grant, copy fails and the fallback `execCommand('copy')` is never reached because `writeText` exists.
- **Evidence:** Electron session docs list `clipboard-sanitized-write`; no packaged Electron runtime was available to reproduce the denial. This remains `Likely`, not `Confirmed`.
- **Fix:** none applied. The deny-all posture is intentional and should not be widened without a runtime check.
- **Verification:** static inspection only; no Electron launch in this cycle.
- **Related:** `copyText()` in `frontend/src/engines/export.ts`; `TopBar` copy action; `preload.cjs` currently exposes no clipboard bridge.

### [BH-05] Default Compose profile published the tokenless proxy path on all interfaces | Medium | Confirmed | Security | Fixed
- **Location:** `docker-compose.yml:21-29` (sealed revision); `backend/app/core/security.py:139-143`.
- **Evidence binding:** the frontend published `"5173:80"`; the backend had `TRUST_PROXY: "true"` and no `API_TOKEN`; `_authorized` accepts any private `client_host` when `trust_proxy` is true.
- **Problem:** `docker compose up` exposed nginx on every host interface. Nginx reached the backend from a private container address, so the backend treated the request as trusted and allowed it without a token. On a cloud VM or shared LAN, anyone who could reach port 5173 could use the API.
- **Evidence:** Compose/security trace; no Docker runtime was available, so this was inspected rather than executed.
- **Fix:** bind the default frontend port to `127.0.0.1:5173:80`, matching the backend's loopback-only publication. Hosted deployments must deliberately publish the port and configure `API_TOKEN` plus web-client token injection.
- **Verification:** YAML review; `docker compose config` could not run because Docker is unavailable. This is recorded as an unexecuted verification, not a pass.
- **Related:** `.env.example` documents `API_TOKEN`; `docs/limitations.md` states that hosted deployments need the token boundary.

## Behavior & Impact

The hardening commit changes the API boundary, export path and edit persistence. The table separates intended changes from the defects above.

| Scenario | Before | After | Workflow | Evidence |
|---|---|---|---|---|
| Hosted SSE with a token containing `+`, `/` or `=` | 401; generation progress never connects | Authenticated; route-level response reached | Generation progress | BH-01 regression |
| Two edits while the first autosave is slow | Second PATCH starts immediately; older completion can win | Second PATCH waits; latest edit wins | Code/layer editing | BH-02 regression |
| Default `docker compose up` | API reachable through `5173:80` from the LAN without a token | Frontend bound to loopback; remote access requires deliberate publication and token setup | Local Docker | BH-05 inspection |
| PDF export | Browser print dialog | Server-side true-vector PDF | Export menu | Existing export smoke test |

**Required fixes (done):** keep URL-decoded SSE tokens, serialized autosave writes, and loopback-only default Compose publication. Acceptance checks are the two new regressions plus a manual `docker compose config` on a machine with Docker.

**Maintainer choice:** Electron permissions. Recommended option is a preload clipboard bridge using Electron's `clipboard` module (keeps deny-all), or allow only `clipboard-sanitized-write` if the bridge is too large for this cycle. Allowing all permissions is not recommended.

## Needs Your Decision

- **BH-04 — Electron clipboard permission.** `Likely`, not reproduced. Options: (A) add `copyText` to `preload.cjs` using Electron `clipboard.writeText` and call it from the renderer; (B) allow only `clipboard-sanitized-write` in the permission handler; (C) leave deny-all and accept that copy may fail on some platforms. Recommendation: A, because it preserves the deny-all boundary and removes the web-permission dependency.
- **Hosted token injection.** The default Compose profile is now local-only, but a hosted deployment still needs a deliberate port publication plus a way to inject `API_TOKEN` into the static frontend. The renderer already reads `window.__VECTOR_STUDIO_TOKEN__`; no build/runtime injector ships today. This is a deployment feature, not a bug in the sealed diff.

## Removed / Cleaned Code

- `frontend/src/engines/export.ts` — removed `exportPdf(svg, title)`. Proof: repository-wide search found no live import or call; the only other mention is the historical research CSV. The function's former behavior (print window) was replaced by the server-side PDF export in `TopBar.tsx`.

## Not Covered / Limitations

- No packaged Electron runtime, installer, Docker/Compose runtime, nginx container, live provider call, clean-machine install, code-signing check or screen-reader pass was executed.
- `ruff`, `bandit`, `pip-audit` and `eslint` are not installed; manual review covered the changed Python/TypeScript/JS surfaces.
- `pytest` from the repository root still collects duplicated release tests under `frontend/release-*`; the authoritative run is from `backend/`.
- The Electron clipboard finding is `Likely`, not reproduced; a packaged Windows run with the Copy action is needed to settle it.
- Coverage is complete for the 41 selected files, but this is not a claim that the whole repository is defect-free.

## Recommended Follow-ups

- Add CI for `ruff`, `bandit`, `pip-audit`, `eslint`, `docker compose config` and `node --check` on Electron scripts.
- Add a packaged-Electron smoke test for clipboard copy, external-link handling and navigation denial.
- Add a hosted deployment path that injects `API_TOKEN` into the frontend at container start, rather than relying on a manual global.
- Consider a short-lived, single-use SSE ticket instead of putting the long-lived API token in the query string; query strings are commonly logged by proxies.
