# Baseline — before the artifact-contract cycle

Recorded on branch `modernize/2026-12-02`, before the cycle 2 implementation. Evidence labels are `observed` unless noted.

## Code and tests

- Master at `87c5360`; three earlier commits on the branch preserved prior work: `73598d1` (APP-016 xKiro provider), `c00c5cd` (APP-014 desktop image input), `6141c24` (competitive research evidence and Brain blueprint).
- Backend: **32 tests passing**, no certificate, no colour-count enforcement, no deterministic assurance stage, no schema migration for `generations.certificate`.
- Frontend: **19 tests passing**, typecheck and production build clean. `GenerationSettings` had a boolean `color_simplification` prompt hint but no numeric colour control; no certificate in the store or UI.
- `ALLOWED_ATTRIBUTES` existed in `backend/app/engines/svg_security.py` but was never enforced; the client had a separate, slightly different list. Preview and export could disagree on attributes.
- `generation.metrics` events existed but carried usage/timing only; no measured artifact properties were emitted or stored.
- Export had no provenance and embedded no certificate; lean profiles retained any metadata already present in the document.

## Research state

- `docs/research/evidence/source-extract.md` (1118 lines) extracted the 27-page competitive PDF; the central requirement was explicit colour-count control with constrained palettes and predictable geometry.
- `docs/product/BRAIN-BLUEPRINT.md` scored the gap; `docs/product/ROADMAP.md` held nine proposed cycle 2 items (APP-017…APP-025).
- Load-bearing unknown: whether a deterministic palette pass degrades geometry. No experiment had been run.
- Stored production corpus: `data/vector-studio.db` contained no generations with SVG, so the spike used a deterministic mock-provider corpus rather than user artifacts.

## Consequences for the cycle

Because the baseline had no stored artifacts and no live user data to preserve, the implementation could add opt-in fields with backwards-compatible defaults (`color_mode="unlimited"`, `optimize_preset="none"`) and a forward-only SQLite migration. The post-cycle state is recorded in `VALIDATION.md` and `CHANGELOG.md`.
