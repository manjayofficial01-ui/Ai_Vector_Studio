# Changelog — cycle 2 (artifact contract)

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
