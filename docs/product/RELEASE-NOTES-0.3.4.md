# Release notes — 0.3.4

**Date:** 5 December 2026
**Kind:** feature release (external review implementation wave)

## Highlights

This release folds the complete implementation of the external review's
remaining recommendations into the desktop installer. Security and durability
fixes shipped in 0.3.3; this release adds the features that were missing
against competitors. Full map: `docs/product/REVIEW-IMPLEMENTATION-2026-12-05.md`.

### Production & print output

- **ASE export** — Adobe Swatch Exchange files from the export menu, with
  valid ASEF binary framing.
- **Named spot colours** — `Name:#hex` swatches (optionally Pantone) are snapped
  to artwork paints in CIELAB distance, recorded in `vs-separations` metadata
  and inert `data-ink` attributes, and reported as matched/unmatched on the
  artifact certificate.
- **Knockout and overprint** flags for spot-colour workflows.
- **Deterministic preflight** — open paths, duplicate paths, minimum stroke and
  gap, tiny objects, live text, raster content, colour-count and
  white-underbase checks, attached to the certificate with blocking-issue
  warnings.
- **Print bleed** for true-vector PDF and EPS exports (`bleed_mm`).
- **DXF layer naming** now prefers spot-ink and cut attributes.

### Cutting workflows

- **Centreline tracing** — Zhang-Suen thinning with skeleton graph walking
  produces stroke-only paths for vinyl and laser cutters, with kerf
  compensation (`kerf_mm`) and `data-cut`/`data-kerf-mm` annotations.
- **Primitive fitting** — conservative circle, ellipse and rectangle fitting
  for single-loop components.
- **Gradient fitting** — linear RGB gradients fitted to smooth colour ramps
  with direction and residual gates.

### Local AI models

- **Keyless loopback adapter** — talk to runtimes on your own machine with no
  API key and no `ALLOW_LOCAL_PROVIDERS` override: the `local-model` provider
  type permits loopback only.
- **Runtime detection** — Settings scans Ollama, LM Studio, llama.cpp server,
  Jan, LiteLLM, text-generation-webui, vLLM and SGLang ports on loopback and
  adopts the first responsive runtime and its model catalogue.
- **Model autodiscovery** from each runtime's `/v1/models`.

### Automation

- **Batches** — server-side batch records with bounded concurrency, generation
  reuse, restart reconciliation and a ZIP download containing exports plus
  `manifest.json`.
- **Scoped API keys** — `read`, `generate`, `export`, `admin` scopes enforced
  per route; keys are SHA-256 hashed at rest and revocable immediately.
- **`avel` CLI** — `vectorize` (directory batch through the API), `watch`
  (drop-folder polling), `benchmark` (offline tracer scoring), with safe
  archive extraction and scoped-token support.

### Quality

- **Preprocessing** — auto-crop, deskew, background removal and 2–4× upscale
  with recorded transform metadata.
- **Benchmark harness** — deterministic SSIM/MAE/colour-similarity scoring of
  the offline tracer via resvg rasterization; JSON + Markdown reports.

## Verification

- Backend: 159 tests passed (includes new production, automation,
  local-model, centreline and benchmark suites).
- Frontend: 57 tests passed, TypeScript clean.
- Packaged build checks are recorded in `docs/product/VALIDATION.md`.

## Notes

- The installer remains unsigned; SmartScreen may show a warning.
- Bundled model weights, OCR, signed installers and marketplace plugins remain
  future work (external licensing/accounts required).
