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

## Parametric head cycle (2026-12-03)

- **Observed starting point:** clean `main` at `c709d0a`, backend 81 tests (exit 0), frontend 33 tests / typecheck clean. No 3D, quaternion, projection or spline code existed; NumPy was used only by `fidelity.py`. No new database migration is planned for S1.
- **Research input:** `drawing head.html` supplied a four-layer parametric head specification and `ParametricHeadRig v1.0`; `docs/product/PARAMETRIC-HEAD-BRAIN-BLUEPRINT.md` scored it and proposed a second, pure Head Geometry Brain feeding the existing artifact assurance pipeline.
- **Constraint carried forward:** the documented non-goals exclude tracing and pen tooling. This cycle adds procedural generation only; it does not turn the studio into a tracing editor.
- **Unknowns:** no user demand evidence, no measured render budget, no licensing decision for anthropometric datasets. S1 therefore uses constructive defaults from the specification and labels all demographic inputs as stylisation.
