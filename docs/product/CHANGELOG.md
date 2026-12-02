# Changelog — cycle 2 (artifact contract)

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

**Verified**

- Backend: 51 tests passing (`pytest -q`), no warnings.
- Frontend: 24 tests passing, `npm run lint` clean, `npm run build` successful (index chunk 232.58 kB / 71.79 kB gzip; CodeMirror lazy chunk 444.72 kB).
- Spike: 20 quantisations over five generated artifacts; nodes, paths and `d` attributes identical in every run.

**Not covered by this cycle**

- APP-019 undo/redo, APP-023 reference-assets port, APP-025 full benchmark harness remain proposed.
- Manual screen-reader verification of accessible SVG, real-provider colour fidelity after enforcement, Docker/GUI verification: not exercised in this session.
