# CONCEPT — Vector Studio

## Problem
Turning a raster image into an editable, structured SVG normally means either a dead-end tracing tool that emits thousands of meaningless paths, or a frontier-model call that is slow, expensive, and impossible to inspect. Reference research shows a specialized model can sustain >10k-token SVG output, but users need to swap models, inspect the stream, repair failures, and keep editing — not just receive a file.

## Target users
- Designers turning logos/illustrations into editable vectors.
- Engineers converting diagrams, floor plans, charts, and UI screenshots.
- Teams self-hosting a reconstruction pipeline with their own multimodal model.

## Core jobs
1. Bring in an image (file, drag-drop, clipboard, sample) and see it correctly normalized.
2. Configure and test a model provider without exposing credentials to the browser.
3. Generate a real SVG with visible progressive output, and stop or resume it.
4. Inspect, validate, and edit the result (source, layers, properties) with a trustworthy preview.
5. Compare against the original and export the exact current document.

## Success metrics
- End-to-end: upload → real inference → streamed SVG → validated preview → export, with a deterministic mock provider and no real credentials.
- Real provider path exercised only when the user supplies configuration; never claimed tested otherwise.
- All generated SVG contains native vector primitives, never an embedded raster.
- Automated tests pass for preprocessing, unsafe SVG rejection, streaming edge cases, and editor sync.

## Constraints
- Local-first: SQLite + local files, no mandatory cloud.
- Model-agnostic: providers behind one adapter interface; frontend never sees provider code.
- Security: untrusted SVG and untrusted image bytes; server-side credentials; SSRF guards.
- Single session build: depth prioritized over breadth; partial features labeled honestly.

## Non-goals
- Reproducing Baidu's MoE model or its neural architecture.
- Claiming photorealistic reconstruction of arbitrary photographs.
- Perfect rendering parity across Inkscape / Illustrator / Figma.
- Shipping a hosted multi-tenant service or auth model in this build.
