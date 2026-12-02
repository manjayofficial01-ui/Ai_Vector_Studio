# Vector Studio — Competitive Inventory Gap Analysis

**Scope:** 231-item master inventory from `docs/research/vector-art-competitive-research.pdf` (pp. 13–21), mapped against the Vector Studio codebase.
**Method:** static reading of `backend/app/`, `backend/tests/`, `frontend/src/` plus targeted keyword searches. No test suite was executed and no server was started.
**Evidence base:** `inventory-gap.csv` (same folder) — one row per inventory item.
**Status vocabulary:** `implemented` = positive code evidence that the capability is present; `partial` = some part exists but the capability is incomplete, unexposed, or only prompt-level; `absent` = the owning module was inspected and contains no implementation; `unknown` = not establishable by static reading. **No item is marked `unknown`** — every absence was confirmed by reading the module that would own the behaviour, not by grep alone.

All behaviour statements are **derived from static analysis**. Runtime behaviour (model output quality, browser codec support, actual pixel metrics) was not observed.

---

## 1. Counts per category

| Category | Items | Implemented | Partial | Absent | Unknown |
|---|---:|---:|---:|---:|---:|
| A. Reference image input and management | 14 | 2 | 3 | 9 | 0 |
| B. Image preprocessing | 18 | 0 | 0 | 18 | 0 |
| C. Color extraction and palette management | 24 | 2 | 6 | 16 | 0 |
| D. Automatic vectorization engine | 34 | 1 | 20 | 13 | 0 |
| E. Geometry optimization | 22 | 2 | 5 | 15 | 0 |
| F. Manual vector illustration and editing | 33 | 1 | 10 | 22 | 0 |
| G. AI-assisted illustration | 25 | 4 | 10 | 11 | 0 |
| H. Preview, comparison and quality assurance | 22 | 8 | 7 | 7 | 0 |
| I. Document and object management | 15 | 3 | 8 | 4 | 0 |
| J. Export, automation and integration | 24 | 6 | 6 | 12 | 0 |
| **Total** | **231** | **29** | **75** | **127** | **0** |

Overall coverage: **29 implemented (12.6%)**, 75 partial (32.5%), 127 absent (55.0%).

By classification: of the 22 **Essential** items, 9 are implemented, 7 are partial, 6 are absent. Of the 86 **Standard** items, 11 are implemented, 28 are partial, 47 are absent. Of the 123 **Advanced**, **Cutting-edge** and **Professional** items, only 9 are implemented — AI-01, AI-15, AI-16, AI-25, EXP-16, EXP-23, GEO-20, QA-12 and QA-18 — and 8 of those 9 are implemented for the "AI-assisted illustration" family rather than for advanced vectorization or print capability.

---

## 2. Most important gaps — every Essential and Standard item that is absent or partial (88 of 88)

### Essential gaps (13)

| ID | Feature | Status | Evidence | Why it matters |
|---|---|---|---|---|
| COL-01 | Number of reference colors to use | partial | `backend/app/engines/prompting.py:142` | Only a boolean `color_simplification` flag, interpolated into the prompt. No numeric colour-count control, and no palette is ever enforced on the output. |
| DOC-02 | Object grouping | partial | `backend/app/engines/prompting.py:43` | Groups come from the model. The user can select/hide/rename/reorder them but cannot create a group or change the model's grouping. |
| EDT-01 | Pen tool | absent | none-found | No drawing canvas anywhere. Artwork can only come from the model or from hand-edited XML. |
| EDT-02 | Bézier curve tool | absent | none-found | No curve-drawing tool; the only way to author a path is to type its `d` attribute. |
| EDT-04 | Node selection and editing | absent | `frontend/src/store/editor.ts:43` | The layer tree selects whole elements by id. Anchor points can only be changed by editing the raw `d` string in CodeMirror. |
| EDT-06 | Curve handle manipulation | absent | none-found | No control-point or tangent-handle UI exists. |
| EDT-10 | Boolean union and subtraction | absent | none-found | No boolean path operation in frontend or backend. Overlaps from the model are never resolved. |
| EDT-33 | Undo, redo and editing history | partial | `backend/app/db/repository.py:352` | A `revisions` table exists but records only generated output; there is no undo/redo stack, user edits are never versioned, and no route exposes revisions. |
| QA-14 | Actual output color count | absent | none-found | Nothing counts distinct colours in the generated SVG, so the user cannot verify palette conformity. |
| VEC-12 | Color region segmentation | partial | `backend/app/engines/scene.py:29` | Regions exist only because the prompt asks the model to draw them. No deterministic colour-region segmentation produces vector regions. |
| VEC-15 | Bézier curve fitting | partial | `backend/app/engines/prompting.py:32` | Outputs genuinely are cubic Bézier paths, but they are model-authored. The code contains no curve-fitting algorithm — only validation that permits the commands. |
| VEC-22 | Closed-path reconstruction | partial | `backend/app/engines/prompting.py:17` | Silhouettes are requested as closed outlines by prompt text; no reconstruction algorithm exists. |
| VEC-24 | Compound paths and holes | partial | `backend/app/engines/svg_security.py:37` | `fill-rule` is permitted and the prompt asks for underlying geometry behind overlaps, but no hole or compound-path construction code exists. |

### Standard gaps (75)

| ID | Feature | Status | Evidence | Why it matters |
|---|---|---|---|---|
| COL-02 | Automatic optimal color count | absent | `backend/app/engines/scene.py:29` | The only quantisation is a fixed 6-colour PIL quantize feeding the scene plan. |
| COL-03 | Maximum output colors | absent | none-found | No colour-count ceiling in the settings model, prompt builder or sanitizer. |
| COL-05 | Unlimited colors | partial | `backend/app/engines/svg_security.py:228` | No cap is imposed anywhere, so colours are effectively unlimited — but there is no explicit control. |
| COL-07 | Custom palettes | absent | `frontend/src/components/RightSidebar.tsx:161` | No palette entity, storage, editor or swatch strip; only per-element fill/stroke pickers. |
| COL-08 | Reference eyedropper | absent | none-found | No pixel sampling from the reference image. |
| COL-09 | Color merging | absent | none-found | No operation unifies two similar fills. |
| COL-10 | Color replacement | absent | `frontend/src/store/editor.ts:52` | `setAttributes` edits one element; no document-wide colour replace. |
| COL-11 | Color exclusion | absent | none-found | No mechanism excludes colours from the output. |
| COL-18 | RGB, HSL, HEX and CMYK support | partial | `frontend/src/components/RightSidebar.tsx:161` | Pickers emit 6-digit hex only; no HSL or CMYK entry, conversion or output anywhere. |
| DOC-07 | Layer locking and visibility | partial | `frontend/src/components/RightSidebar.tsx:61` | Visibility is real and persisted; the lock button only flips local React state and does not protect the layer. |
| DOC-09 | Multiple artboards | absent | none-found | One SVG canvas per document; no artboard or page concept. |
| DOC-12 | Autosave and recovery | partial | `backend/app/engines/generation.py:296` | Server-side checkpoints and resume exist, but the edited document is never autosaved (frontend state is in-memory) and there is no recovery UI. |
| DOC-13 | Reusable presets | partial | `backend/app/engines/optimization.py:37` | Built-in optimization presets and generation modes exist; no store for user-defined presets. |
| EDT-03 | Pencil and freehand tools | absent | none-found | No freehand input handling. |
| EDT-05 | Add, delete and join nodes | absent | none-found | No node insertion, deletion or join operation. |
| EDT-07 | Sharp, smooth and symmetrical nodes | absent | none-found | No node-type control. |
| EDT-08 | Rectangle, circle and ellipse tools | absent | none-found | No primitive-drawing tools; shapes arrive only from the model. |
| EDT-09 | Polygon and star tools | absent | none-found | No polygon or star tool. |
| EDT-11 | Intersection and exclusion | absent | none-found | No intersection or exclusion operation. |
| EDT-14 | Stroke width and style | partial | `frontend/src/components/RightSidebar.tsx:190` | Width is editable; linecap, linejoin, dasharray and miter have no control. |
| EDT-16 | Linear and radial gradients | partial | `backend/app/engines/svg_security.py:26` | Gradients are preserved and model-generated, but stops cannot be added, moved or recoloured. |
| EDT-18 | Pattern fills | partial | `backend/app/engines/svg_security.py:26` | `pattern` is allowed and requested by the prompt; no pattern editing UI or synthesis. |
| EDT-20 | Clipping masks | partial | `backend/app/engines/svg_security.py:27` | `clipPath` is preserved, but no clipping control exists in the editor. |
| EDT-21 | Eraser and scissors tools | absent | `frontend/src/store/editor.ts:92` | `deleteElement` removes a whole layer; there is no eraser that splits geometry and no scissors. |
| EDT-22 | Offset paths and contours | absent | none-found | No offset or contour-offset operation. |
| EDT-28 | Typography and text-on-path | partial | `frontend/src/components/RightSidebar.tsx:199` | Existing text content is editable, but there is no typography tool, font picker or text-on-path authoring. |
| EDT-29 | Convert text to outlines | absent | none-found | No text-to-path conversion. |
| EDT-30 | Vector brushes | absent | none-found | No brush or stroke-library feature. |
| EDT-31 | Alignment, snapping and guides | partial | `frontend/src/components/RightSidebar.tsx:219` | Sibling reordering only; no snapping, no alignment distribution, no guides. |
| EDT-32 | Scale, rotate, skew and reflect | partial | `frontend/src/components/RightSidebar.tsx:210` | A free-text `transform` field allows hand-typed matrices; no interactive control. |
| EXP-03 | EPS export | absent | none-found | Export formats are svg/svg-browser/svg-editor/svg-compact/raw/project only. |
| EXP-04 | Vector PDF export | partial | `frontend/src/engines/export.ts:98` | Browser print-to-PDF of an embedded `<img>`, not a PDF writer; no page size, unit, DPI or headless path. |
| EXP-07 | PNG, JPEG and WebP export | partial | `frontend/src/engines/export.ts:84` | PNG and JPEG exist; WebP does not (`exportRaster` supports `png`/`jpeg` only). |
| EXP-11 | Multiple size export | absent | `frontend/src/components/TopBar.tsx:78` | PNG/JPEG are hard-coded to 2048×2048; no size list or preset. |
| EXP-12 | Output dimensions and physical units | partial | `frontend/src/engines/export.ts:43` | `rasterize()` accepts dimensions but the UI hard-codes 2048²; no physical units, DPI or aspect control. |
| GEO-01 | Path accuracy adjustment | partial | `backend/app/engines/optimization.py:59` | Accuracy is only numeric rounding (2 dp / 1 dp) plus a prompt-level coordinate instruction; no simplification tolerance. |
| GEO-03 | Corner sensitivity | absent | none-found | No corner detection or preservation parameter. |
| GEO-04 | Curve smoothness | absent | none-found | No smoothing, tension or curvature parameter. |
| GEO-05 | Node density | absent | none-found | No node-density target; the prompt only asks to avoid unnecessary points. |
| GEO-06 | Minimum shape size | absent | `backend/app/engines/svg_security.py:231` | Sanitizer stats are upper limits only; no minimum feature size is defined or enforced. |
| GEO-07 | Speckle removal | absent | `backend/app/engines/optimization.py:37` | The optimizer removes metadata, unused defs, redundant groups and empty groups — it never inspects path geometry. |
| GEO-12 | Adjacent region merging | absent | none-found | No region adjacency analysis or merge. |
| PRE-01 | Brightness adjustment | absent | `backend/app/engines/preprocessing.py:74` | Only EXIF transpose, alpha flatten and bicubic pad/resize exist; profile overrides are limited to size, padding, flatten_alpha, label. |
| PRE-02 | Contrast adjustment | absent | `backend/app/engines/preprocessing.py:74` | No contrast, curve or levels operation. |
| PRE-03 | Saturation adjustment | absent | `backend/app/engines/preprocessing.py:74` | No saturation or HSL conversion; the processed image is always RGB. |
| PRE-04 | Exposure and gamma correction | absent | `backend/app/engines/preprocessing.py:74` | No gamma or exposure parameters anywhere. |
| PRE-05 | Image sharpening | absent | `backend/app/engines/preprocessing.py:74` | No unsharp mask; the only PIL filter in the codebase is FIND_EDGES in the scene estimator. |
| PRE-06 | Image smoothing | absent | `backend/app/engines/preprocessing.py:74` | No blur or smoothing; resampling is bicubic only. |
| PRE-07 | Noise reduction | absent | `backend/app/engines/preprocessing.py:74` | No denoise or median filter. |
| PRE-08 | Grayscale conversion | absent | `backend/app/engines/preprocessing.py:74` | Every profile emits RGB or RGBA. |
| PRE-09 | Threshold adjustment | absent | `backend/app/engines/preprocessing.py:74` | No binarisation or threshold parameter. |
| PRE-10 | Background color removal | absent | `backend/app/engines/preprocessing.py:65` | `_flatten_alpha` composites onto white — background flattening, not removal. No keying or flood-fill. |
| QA-05 | Reference overlay with opacity | partial | `frontend/src/components/ComparePane.tsx:121` | Overlay mode uses a hard-coded 50% opacity; there is no user control. |
| QA-06 | Synchronized zoom and pan | absent | `frontend/src/components/PreviewPane.tsx:82` | Zoom/pan exist for one viewport only. The split view and Compare pane render two images in a static grid with no shared transform, and Compare has no zoom at all. |
| QA-07 | Outline-only preview | absent | none-found | No stroke-only or fill-none rendering mode. |
| QA-08 | Anchor point visualization | absent | none-found | No anchor or handle overlay on the preview. |
| REF-01 | PNG, JPEG, WebP, BMP, TIFF and GIF import | partial | `backend/app/engines/ingestion.py:14` | The magic-byte allow-list covers PNG, JPEG, BMP, TIFF and WebP; GIF is absent and rejected. |
| REF-05 | Reference image layers | absent | `backend/app/engines/semantic.py:42` | The layer tree is built only from the generated SVG. |
| REF-06 | Reference opacity adjustment | absent | `frontend/src/components/ComparePane.tsx:121` | The only opacity in the UI is the fixed 50% result blend (see QA-05). |
| REF-07 | Lock reference layer | absent | `backend/app/engines/semantic.py:60` | The tree always reports `locked=False`; there is no reference-layer lock concept. |
| REF-08 | Crop, rotate, flip and resize | partial | `backend/app/engines/preprocessing.py:74` | Only EXIF auto-orientation and a fixed square resize; no crop, manual rotate or flip. |
| REF-12 | Region-of-interest selection | absent | `frontend/src/components/PreviewPane.tsx:37` | No rectangle or lasso ROI; no ROI is sent to the backend. |
| VEC-02 | Black-and-white tracing | absent | `backend/app/engines/preprocessing.py:74` | No binarisation and no BW mode. |
| VEC-03 | Grayscale tracing | absent | `backend/app/engines/preprocessing.py:74` | The reference is always RGB/RGBA, so no grayscale-to-vector path exists. |
| VEC-04 | Multicolor tracing | partial | `backend/app/engines/generation.py:131` | Colour reaches the model intact so multi-colour output is the default outcome, but there is no distinct multi-colour tracing engine. |
| VEC-05 | High-fidelity photographic tracing | partial | `backend/app/engines/prompting.py:88` | The `photo` mode explicitly says to simplify and not trace pixels; the Help dialog calls photographic reconstruction approximate. |
| VEC-06 | Outline tracing | absent | none-found | No stroke or outline extraction, no centreline-vs-outline decision. |
| VEC-08 | Logo tracing | partial | `backend/app/engines/prompting.py:47` | Explicit logo/icon guidance exists, but no dedicated logo mode or geometric cleanup stage. |
| VEC-09 | Sketch tracing | partial | `backend/app/engines/generation.py:131` | A sketch raster follows the generic path; no sketch mode and no sketch cleanup. |
| VEC-10 | Line art tracing | partial | `backend/app/engines/generation.py:131` | Same generic path only; no line-art mode or stroke-preserving pipeline. |
| VEC-11 | Edge detection | partial | `backend/app/engines/scene.py:26` | `FIND_EDGES` yields an edge-density statistic for categorisation; no edge map is ever produced or traced. |
| VEC-16 | Cubic and quadratic curves | partial | `backend/app/engines/svg_security.py:160` | Commands are permitted and requested, but nothing constructs or fits a curve. |
| VEC-23 | Open-path reconstruction | partial | `backend/app/engines/prompting.py:31` | Straight edges are requested as lines/polylines; no reconstruction algorithm. |
| VEC-25 | Overlapping shape generation | partial | `backend/app/engines/prompting.py:25` | Overlap handling is delegated to the model by prompt instruction only. |
| VEC-26 | Non-overlapping shape generation | absent | none-found | No boolean flattening or overlap removal runs on the output. |

---

## 3. Where the architecture concentrates its value — and where the product is thin

### Strong: the generation pipeline, the security boundary, and the inspection loop

Vector Studio's real strength is a **narrow, well-executed slice**: reference image in → validated, editable, semantically-organised SVG out. Three categories carry that value.

**Category J (export/automation/integration) — 6 implemented, 6 partial.** The export layer is the most complete part of the product. `backend/app/engines/exporting.py` re-sanitises every payload, four SVG profiles are shipped (original/browser/editor/compact) with a test asserting each stays valid, and PNG/JPEG/transparent-PNG output works. The REST API is real, versioned and typed. The SVG sanitisation boundary (`backend/app/engines/svg_security.py`) is genuinely serious: `defusedxml`, element and attribute allow-lists, byte/depth/element/path-command limits, id canonicalisation, broken-reference and cycle detection, and a mandatory `raster-image` error that guarantees the output is true vector. A mirrored client-side allow-list in `frontend/src/engines/incrementalSvg.ts` keeps the live preview safe too. **EXP-23 and EXP-24 are the two items a competitor could not easily copy.**

**Category H (preview/comparison/QA) — 8 implemented, 7 partial, the strongest profile in the product.** The Compare pane implements four modes (side, slider, overlay, difference), the preview has zoom/pan/checkerboard/fullscreen, the semantic tree exposes real document statistics, and `backend/app/engines/fidelity.py` computes SSIM, histogram-intersection colour similarity, edge similarity, MAE and RMSE with numpy. Notably, the product *refuses* to overclaim: the API returns a note stating the metrics "do not establish semantic fidelity" (`backend/app/api/v1.py:370`) and the UI repeats it. That honesty is a differentiator, not a weakness.

**Category G (AI-assisted illustration) — 4 implemented.** `AI-01` (image-to-vector generation) is fully real: a streaming, cancellable, checkpointing, resumable orchestrator in `backend/app/engines/generation.py`. `AI-15` (semantic layer organisation) and `AI-16` (automatic region naming) are genuinely implemented through `backend/app/engines/semantic.py`, which turns the model's output into a named, hierarchical, addressable object tree — this is what makes the result *editable* rather than just a flat SVG. `AI-25` (automatic quality assessment) is real. The gap is that the AI layer only ever works in one direction: image in, one document out.

### Thin: every manual-editing surface, every raster-control surface, and all deterministic geometry

**Category F (manual editing) — 1 implemented, 10 partial, 22 absent. This is the product's largest hole.** The editor is a *document inspector*, not a drawing tool. `frontend/src/store/editor.ts` offers eight structural operations — set attributes, rename, visibility, text content, delete, duplicate, reorder, format — all operating on whole elements by id. There is **no pen tool, no Bézier tool, no node selection, no handle manipulation, no boolean operations, no shape builder, no eraser/scissors, no offset, no typography tool, no brush, no snapping, no guides** and no interactive transform control. A user who wants a specific curve must type its `d` attribute in CodeMirror. Worse, **there is no undo stack** — `applyEdit` overwrites the canonical document in place (`frontend/src/store/useStudio.ts:252`), so every manual edit is immediately unrecoverable. This is the single most consequential gap: it makes the product safe to *inspect* a result but unsafe to *work* on one.

**Category B (image preprocessing) — 0 of 18 implemented. A total blank.** `backend/app/engines/preprocessing.py` performs exactly three things: EXIF transpose, alpha flatten, and a bicubic pad-to-square. Every tonal and cleanup control in the inventory — brightness, contrast, saturation, gamma, sharpening, smoothing, denoise, grayscale, threshold, background removal — is absent, and so are all nine AI preprocessing items. A user cannot prepare a washed-out, noisy, low-contrast or background-heavy scan for reconstruction. The only related feature that works is alpha preservation (`COL-23`, implemented via the `preserve-alpha` profile).

**Category D (vectorization engine) — 1 implemented, 20 partial, 13 absent.** This is the category where the *architecture* most constrains the product. Vector Studio does not trace: it asks a multimodal language model to write SVG. The consequence is visible throughout the category — 20 items are `partial` because the capability is **delegated to the prompt** rather than implemented. The prompt at `backend/app/engines/prompting.py:27-45` instructs the model to use rects, circles, ellipses, lines, polylines, polygons and Bézier paths, to use gradients and symbols, to avoid micro-shapes, and to close every element. The code then only *permits and validates* the result. There is no curve fitting, no contour extraction, no segmentation algorithm, no edge map, no colour quantisation of the output, no boolean flattening, no hole construction, no symmetry detection, no pattern factoring, no selective region tracing and no algorithm selection. Many `partial` verdicts here are honest acknowledgements that "the model is asked to do this" is not the same as "the product does this". This is a defensible architectural choice for quality-per-effort — but it means **the product has no deterministic, tunable, reproducible vectorization engine**, which is what the majority of the D inventory describes.

**Category E (geometry optimization) — 2 implemented, 5 partial, 15 absent.** `backend/app/engines/optimization.py` is a genuine, loss-aware, three-preset file-size optimiser (metadata and unused-defs pruning, numeric-precision reduction, group flattening, whitespace compaction) and `GEO-20` is fully implemented. But it never inspects *geometry*. There is no node reduction, no adaptive simplification, no speckle removal, no corner sensitivity, no curve smoothness, no node density, no minimum shape size, no tangent matching, no curve fairing, no gap/seam correction, no self-intersection detection, no shared-boundary optimisation and no topology preservation at the shape level. `GEO-17` and `GEO-18` are the practical risks: the validator confirms the path *syntax* is legal and the document *root* is closed, but never checks whether a subpath is open or whether a path self-intersects — so malformed geometry passes the "valid" gate.

**Category C (colour) — 2 implemented, 6 partial, 16 absent.** Dominant-colour extraction (`COL-06`) and alpha preservation (`COL-23`) work. Everything else — palette management, eyedropper, merging, replacement, exclusion, locking, tolerance, spot colours, separation, regional control, histogram — is missing. The single most consequential item is `COL-01`, which is Essential: the product has no way to say "use 8 colours". The `color_simplification` boolean is a prompt sentence, not a control, and no palette is ever enforced or verified (which is why `QA-14` — actual output colour count — is also absent).

**Category I (document management) — 3 implemented, 8 partial.** The layer tree, object naming and z-order reorder work well. The gaps are user-facing control over that structure: groups cannot be created, the lock button is cosmetic, there are no artboards, no autosave of the edited document, no user presets, and **no version history UI despite the `revisions` and `checkpoints` tables already being written** (`backend/app/db/database.py:79`, `backend/app/engines/generation.py:375`). No route exposes them. That is a cheap gap to close: the storage already exists.

**Category A (reference input) — 2 implemented, 3 partial, 9 absent.** Drag-drop, clipboard paste and the five formats that work are solid. Beyond that the product handles exactly one reference image: no multiple references, no style-vs-composition split, no ROI, no registration, no crop/rotate/flip, no reference layers and no quality assessment.

### The structural summary

| Where the product is strong | Where the product is thin |
|---|---|
| Generation pipeline: streaming, cancellation, checkpointing, resume (`backend/app/engines/generation.py`) | Any manual path authoring: pen, Bézier, nodes, handles, booleans (`frontend/src/store/editor.ts` only does element-level edits) |
| Security boundary: allow-lists, limits, id/reference/cycle repair, raster ban (`backend/app/engines/svg_security.py`) | Any raster conditioning: 18 of 18 preprocessing items (`backend/app/engines/preprocessing.py`) |
| Semantic layer: named tree, stats, addressable objects (`backend/app/engines/semantic.py`) | Any deterministic geometry: 15 of 22 optimisation items, incl. self-intersection and path-closure checks (`backend/app/engines/optimization.py`) |
| Fidelity diagnostics, honestly labelled (`backend/app/engines/fidelity.py`) | Any palette or colour-count control (`COL-01` Essential is only a prompt string) |
| Export formats and re-sanitisation (`backend/app/engines/exporting.py`) | Batch/CLI/SDK/plugin surfaces, EPS/DXF, print features (only `desktop_entry.py` argparse for the Electron shell) |

The product is **a trustworthy generator with a safe inspection loop**, not yet an editing environment. The highest-leverage next investments, in order, are: an undo/redo and revision-browsing layer (the storage already exists), path-level node editing, a real colour-count control with output-colour verification, an editing-surface API for geometric cleanup, and a usable set of raster preprocessing controls.
