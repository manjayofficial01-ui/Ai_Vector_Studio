# 80/20 distillation — External review, 5 Dec 2026

**Objective.** Convert the attached 20-page review into the smallest set of ideas that explain most of the product risk and opportunity, then use that ranking to drive bounded code changes.

**Source coverage.** Full PDF read and extracted on 5 Dec 2026 (20 pages; §1–9). Every finding was re-checked against the current `v0.3.2` source in this workspace on the same date. Source locators below are PDF section/page; code locators are file:line from the current tree.

**Evidence lanes.** `Source says` = the review's claim. `Mentor explanation` = this distillation. `Inference` = my consequence, not observed. `External evidence` = competitor/pricing claims taken from the review's cited vendor pages; not independently re-verified here.

## Coverage ledger

| PDF section | Pages | Covered | Verification method |
|---|---|---|---|
| §1 Executive summary / scorecard | 1–2 | Yes | Read; scorecard claims mapped to §5/§7 |
| §2 Repo audit | 2–3 | Yes | Read; checked against code by three independent read-only passes |
| §3 Competitive set | 3–5 | Yes | Read; competitor facts marked as vendor/review claims |
| §4 Feature gaps 4.1–4.13 | 5–10 | Yes | Read; current support checked in code |
| §5 Bugs S1–S16 | 11–17 | Yes | Read; all 16 claims verified file-by-file; several probes reproduced |
| §6 Hardening checklist | 18 | Yes | Read; used as acceptance checklist |
| §7 Strategy / phases / KPIs | 18–19 | Yes | Read; used only for prioritisation, not executed |
| §8 Verification log / §9 Bottom line | 20 | Yes | Read; review's own limitations preserved |

## Priority engine (Importance Score = CL×8 + FD×7 + RT×5)

`CL` conceptual leverage, `FD` foundational dependency, `RT` retention/transfer value. Thresholds are coaching defaults, not scientific constants. Mandatory overlay (`M1` safety, `M2` required, `M4` costly downstream error) overrides score.

| Rank | Idea (source locator) | CL/FD/RT | Score | Tier | Overlay | Verdict in current code |
|---|---|---|---|---|---|---|
| 1 | **API has no authentication** (§5 S3, p12/15) | 5/5/5 | 100 | A | M1, M2 | Confirmed: bare `APIRouter`, no `Depends`, CORS only; Docker exposes `8000:8000` |
| 2 | **Untrusted SVG can crash the sanitiser** (§5 S1, p11/13–14) | 5/5/4 | 95 | A | M1, M4 | Confirmed: recursive `<use>` walk, ~1000-hop chain → `RecursionError` → 500 on validate |
| 3 | **Upload decodes before pixel cap** (§5 S2, p12/14–15) | 5/5/4 | 95 | A | M1 | Confirmed: `exif_transpose()` loads pixels before the `max_pixels` check |
| 4 | **Undo/redo + persisted edits missing** (§4.5, p8) | 5/3/5 | 86 | A | M4 | Confirmed: no history stack; `applyEdit` overwrites in-memory SVG; only CodeMirror has local text history |
| 5 | **Production export formats missing** (§4.2, p7) | 5/3/5 | 86 | A | M4 | Confirmed: six export values only; PDF is `window.print()`; no DXF/EPS/vector-PDF/SVGZ |
| 6 | **Keys at rest in plaintext** (§5 S5, p12/16) | 4/4/5 | 85 | A | M1 | Confirmed: `api_key TEXT`, verbatim write, DB mode 0644 |
| 7 | **Documented limits are dead code** (§5 S4, p12/15–16) | 4/4/4 | 80 | A | M4 | Confirmed: `max_generation_seconds` and `provider_max_response_bytes` have zero call sites; path-command cap strips instead of rejects |
| 8 | **Job registry leak + unbounded concurrency** (§5 S8/S9, p12/17) | 4/4/4 | 80 | A | M4 | Confirmed: three module dicts never pruned; `create_task` unbounded |
| 9 | **Electron popup/navigation hole** (§5 S7, p12/16–17) | 4/3/4 | 73 | B | M1 | Confirmed: `setWindowOpenHandler(() => allow)`; no `will-navigate` or permission handler |
| 10 | **Batch + CLI + scoped API keys** (§4.3, p7–8) | 4/3/4 | 73 | B | — | Confirmed absent; MCP plumbing exists as a base |
| 11 | **Docker/nginx body cap + headers** (§5 S10, p12/17) | 3/3/4 | 65 | B | — | Confirmed: no `client_max_body_size` (1 MB default), no CSP/gzip in nginx |
| 12 | **JSON body cap; duplicate ids; compact whitespace; URL regex; revisions routes** (§5 S12–S16, p13/17–18) | 2–3/2–3/3–4 | 48–65 | B/C | — | All confirmed; individually cheap, cumulatively real |
| 13 | **Offline AI model** (§4.1, p6–7) | 5/3/5 | 86 | A | — | Confirmed absent, but effort L (model weights, runtime, UI); deferred this cycle |
| 14 | Centreline, primitive fitting, OCR, gradients, preprocessing, benchmark (§4.6–4.11) | 3–4/3/4 | 65–80 | B | — | Confirmed absent; deferred pending benchmark and production formats |
| 15 | Plugins, teams, signed builds, generative prompting (§4.12, §7.3) | 2–3/2/3 | 40–55 | C | — | Deferred; commercial/ecosystem work, not correctness |

**Mandatory-foundation rule.** Security and data-loss items (1–3, 6–9) are prerequisites for any hosted or multi-user story even where their raw score is lower. The review's own build order (§4.13) agrees: security/data first, production output next, quality last.

## Concept capsules for the top ideas

### 1. Authentication boundary
- **Plain language:** A private notebook left open on a shared desk. Anyone who can reach the port can read artwork, create providers and spend API credits.
- **Mechanism:** `APIRouter` has no dependency; CORS is a *browser read* policy, not a caller check. The Electron shell supplies no credential because none exists.
- **Boundary:** loopback-only desktop use reduces exposure but does not eliminate local-process access; Docker publishing makes it network-wide.
- **Trap:** treating `Authorization` in the CORS allow-list as if it enforced auth.

### 2. Reference-cycle walk
- **Plain language:** Following a chain of "see also" notes by hand; after ~1000 notes your memory stack overflows.
- **Mechanism:** Python recursion depth grows with `<use>` chain length; the sanitiser is on the path of every generation's finalisation and `/svg/validate`.
- **Trap:** the existing XML-depth cap does not bound reference-chain depth. Duplicate `<use>` targets collapse to a set, so the failure is depth, not exponential fan-out (review §8 confirmed this).

### 3. Decode-before-limit
- **Plain language:** Weighing a parcel only after unpacking it.
- **Mechanism:** `ImageOps.exif_transpose()` calls `load()`, allocating the full raster. A tiny compressed PNG with huge dimensions therefore bypasses the byte cap's intent.
- **Trap:** `Image.verify()` alone does not produce a usable image, but header `size` is enough to reject before decode.

### 4. Edit durability
- **Plain language:** Editing a document in a text box that forgets everything on refresh.
- **Mechanism:** `applyEdit` mutates a Zustand string; nothing calls the backend. `revisions` rows exist only for generated output and no route exposes them.
- **Trap:** CodeMirror's built-in history covers only the Code tab, not layer/property edits.

### 5. Production output
- **Plain language:** A drawing tool whose "print" button is a screenshot of the browser.
- **Mechanism:** `build_export()` has six values; PDF in the renderer opens a blank window and calls `print()`. Print shops need named spot colours, DXF/EPS and vector geometry.
- **Trap:** "PDF — via print (vector)" in the UI is misleading; the PDF is rasterised through the browser image path.

## Retrieval prompts (answer from memory, then check the source)

1. Why does a small PNG consume 400 MB in this app, and which exact call must move?
2. What is the difference between the XML-depth cap and the `<use>` reference-chain depth?
3. Why is CORS not authentication, and what extra control does loopback binding give you?
4. What does "revisions are write-only" mean in code terms?
5. Which two config settings are documented safety limits with no runtime effect?

## Error log / misconceptions corrected

- Review's S1 says "generation finalisation returns HTTP 500" — verified: the HTTP 500 is on `/api/v1/svg/validate`; inside a job the error is converted to a `generation.failed` event. Both are defects, different surfaces.
- Review's "no DecompressionBomb guard" needs nuance — Pillow's implicit header guard exists but its exception is not caught by the current ingest handler.
- Review's S3 "every route returns 200" is imprecise — some routes legitimately return 201/422/404; the actual defect is that no route checks a credential.
- Review's S10 "no CSP" is true for nginx only — the Electron shell does inject a CSP.

## What was deliberately not adopted this cycle

- Bundling StarVector/OmniSVG weights: large download, GPU/VRAM matrix, licensing/output-rights review; a separate release decision.
- Competitor prices and vendor-quality claims: recorded as external assertions, not independently benchmarked. Keep as `Inference` until a repeatable benchmark exists.
- Building an editor to rival Illustrator: the review's §7.6 warning is accepted; integrate rather than compete.
