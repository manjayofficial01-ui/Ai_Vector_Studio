# SKETCH — Vector Studio

## Primary flow
1. Upload/paste/sample → validate signature → decode with limits → EXIF fix → preprocess to profile → show metadata.
2. Select or create provider → test connection → capabilities gate advanced controls.
3. Choose mode (Auto/Precision/Illustration/Photo/Custom) → Vectorize.
4. SSE events: started → preprocessed → connected → deltas → preview updates → validation → completed.
5. User stops, resumes, edits source, edits layers, compares, exports.

## Error/empty paths
- No image → empty workspace with drop zone and samples.
- No provider → model-not-configured state with link to settings.
- Provider failure → keep raw buffer and last valid preview; show recoverable error; offer resume.
- Invalid intermediate XML → keep last valid preview; show line-level diagnostics.

## Information architecture
- Top bar: brand, project, model selector, connection status, settings, theme, help.
- Left: input + generation controls.
- Center tabs: Preview / Code / Replay / Compare; split views.
- Right: Layers + properties + document stats.
- Bottom: live status bar.

## Low-fidelity layout
```
+--------------------------------------------------------------+
| VS  Project: Untitled   [Model ▾]  ● mock   ⚙  ☀/☾  ?       |
+---------+--------------------------------------+-------------+
| INPUT   |  Preview | Code | Replay | Compare  | LAYERS      |
| [drop]  |                                      | ▸ background|
| meta    |             ARTWORK                  | ▸ subject   |
| samples |                                      | properties  |
| MODE    |                                      | fill/stroke |
| temp    +--------------------------------------+ -------------|
| adv     | status: generating  12.4k chars  take 1           |
| VECTORIZE / STOP / RESUME   Copy SVG | Export ▾             |
+---------+----------------------------------------------------+
```

## Data model (entities)
`Provider`, `Project`, `Image`, `Generation`, `GenerationEvent`, `Revision`, `ReplayCheckpoint`, `ValidationResult`, `FidelityMetrics`.

## API shape
`/api/v1/{models,providers,projects,images,generations,svg,export}` — see `docs/api.md`.
