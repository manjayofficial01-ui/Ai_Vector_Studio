# SVG Generation Competitor Deep Research

**Segment:** AI-powered image-to-SVG / vector generation (2026 market)
**Access date for all sources:** 2026-12-04
**Competitors covered:** Recraft, Ideogram Vector (Ideogram AI), Vectorizer.AI, Adobe Illustrator (Image Trace + Text to Vector Graphic), Figma Vectorize
**Deliverable purpose:** identify cutting-edge SVG-quality controls we do not have in the Unlimited Vector codebase, and map each gap to concrete implementation surfaces.

---

## 1. Methodology

### 1.1 Source tiers

| Tier | Definition | How it was used |
|---|---|---|
| **Tier 1 — Official primary** | Vendor API reference, official product documentation, official help center, official spec pages (W3C/MDN) | Every API parameter, enum, default, and range in this report |
| **Tier 2 — Official secondary** | Vendor blog posts, release notes, pricing pages, official marketing pages | Positioning, availability, pricing, feature existence (not parameter values) |
| **Tier 3 — Archival of Tier 1/2** | Internet Archive (Wayback Machine) captures of vendor pages that block direct access (HTTP 403) | Adobe helpx.adobe.com pages only |
| **Not used** | Third-party blogs, aggregator API docs, model-card paraphrases, forum posts | Excluded from all parameter claims; some were seen in search results and deliberately rejected |

### 1.2 Confidence tags used in this report

- **[High]** — verbatim from a Tier-1 page fetched on the access date (or a Wayback capture of it).
- **[Medium]** — Tier-2 page, or Tier-1 page where the fact is stated but without exact numbers.
- **[Unknown]** — not stated in any source we could reach; deliberately left unknown rather than inferred.

### 1.3 Tooling constraints (affects coverage, stated for honesty)

- The `websearch` tool returned HTTP 402 (Payment Required) for every query on the access date. All discovery was therefore done by **direct URL fetching**, vendor `llms.txt` documentation indexes, and the Wayback Machine CDX API (site-index queries). This means coverage is deep on the five requested competitors but the report cannot claim exhaustiveness about the whole market.
- `helpx.adobe.com` returns HTTP 403 to our fetcher; Adobe content was read from Wayback Machine captures of the same Adobe URLs (Tier 3, capture dates noted per source).
- `platform.recraft.ai` returned transport errors; Recraft content came from `www.recraft.ai/docs` (their current official Mintlify documentation, Tier 1).

### 1.4 Competitor-set decision

The requested top-5 set was **kept unchanged**. Rationale: the five cover the three distinct commercial approaches in this segment — (a) dedicated raster-to-SVG vectorizers (Vectorizer.AI), (b) generative models with native SVG output (Recraft, Ideogram Vector), (c) incumbent design tools with built-in vectorization (Adobe, Figma). Academic options (OmniSVG, StarVector) and open-source tracers (VTracer) were considered as swaps but rejected: they are research/obby-grade releases without the production control surfaces that this gap analysis needs. VTracer in particular is algorithmically similar to our own `tracer.py` (color quantization + curve fitting) and would not surface new *control* gaps.

### 1.5 Codebase baseline examined (for gap mapping)

Backend engines: `backend/app/engines/` — `prompting.py`, `synthesis.py`, `validation.py`, `svg_security.py`, `optimization.py`, `palette.py`, `fidelity.py`, `artifact.py`, `accessibility.py`, `assurance.py`, `semantic.py`, `scene.py`, `exporting.py`, `tracer.py`, `provenance.py`, `preprocessing.py`.
Frontend: `frontend/src/components/` (notably `LeftSidebar.tsx` generation controls, `RightSidebar.tsx` certificate panel, `ComparePane.tsx` fidelity diagnostics).
Tests: `backend/tests/` (`test_artifact.py`, `test_palette.py`, `test_assurance.py`, `test_engines.py`, …).

Key existing strengths (so gaps below are real gaps, not duplicates): deterministic palette enforcement with ΔE reporting (`palette.py`), measured `ArtifactCertificate` with provenance (`artifact.py`, `assurance.py`, `provenance.py`), sanitizing security boundary on every pass (`svg_security.py`), WCAG title/desc/role guarantee (`accessibility.py`), SSIM/MAE/RMSE/histogram fidelity diagnostics (`fidelity.py`), a local cubic-Bézier tracer with Douglas–Peucker simplification and Catmull-Rom corner-preserving fitting (`tracer.py`), a deterministic visual guide injected into the prompt (`scene.build_visual_guide()` — dominant colors + 4×4 spatial mean-color grid + exact canvas/viewBox statement), and a "Quality & geometry rules" prompt block (`prompting.py` — overlap/gap-free regions, cubic-Bézier guidance, path-count targets, SVG-only output contract). Because these exist, no gap below asks for prompt-level color/layout grounding or basic geometry instructions — those are already covered.

---

## 2. Competitor profiles

### 2.1 Vectorizer.AI — the control-surface leader

**Positioning:** dedicated image-to-vector API (SVG/EPS/PDF/DXF/PNG) with the deepest parameter surface in the market. Tier 1, high confidence.

**Endpoints** (source: https://docs.vectorizer.ai/api/documentation, fetched 2026-12-04) **[High]**

- `POST https://api.vectorizer.ai/api/v1/vectorize` — multipart upload (`image`, `image.base64` ≤1 MB, `image.url`, `image.token`)
- `POST https://api.vectorizer.ai/api/v1/download` — re-download in other formats/parameters from a stored `image.token` / `receipt`
- `DELETE` (delete stored result) and `GET /account` — documented in the API documentation index **[High]**
- Auth: HTTP Basic (`api_key:[secret]`)

**Verified parameters (exact, from the API documentation page)** **[High]**

| Parameter | Type / range | Default | Notes |
|---|---|---|---|
| `mode` | `production` \| `preview` \| `test` \| `test_preview` | `production` | production = 1.000 credits; `preview` = 0.200 credits, 4× PNG with discreet watermark, ignores contradictory params; `test`/`test_preview` = free, heavy watermark, returns `X-Credits-Calculated` header |
| `input.max_pixels` | int, 100–3145828 | `2097252` | max upload 33,554,432 px, shrunk to this |
| `policy.retention_days` | int, 0–30 | `0` | >0 returns `X-Image-Token`; first day free then 0.010 credits/day; enables cheap re-download & re-processing |
| `processing.max_colors` | int, 0–256 | `0` | 0 = unlimited; `1` and `2` both mean 2 colors; note: gap filler (on by default) adds mixtures of selected colors unless disabled |
| `processing.palette` | `'[color][-> remapped][~ tolerance];'` up to 1024 colors | empty | CSS colors; detected colors within tolerance snap to nearest palette color, optional remap; tolerance = fractional ARGB distance, 0–2.0, **default 2.0** (snap to nearest always); fully transparent palette colors remove matched colors |
| `processing.shapes.min_area_px` | float, 0.0–100.0 | `0.125` | shapes below this area discarded |
| `output.file_format` | `svg` \| `eps` \| `pdf` \| `dxf` \| `png` | `svg` | |
| `output.svg.version` | `svg_1_0` \| `svg_1_1` \| `svg_tiny_1_2` | `svg_1_1` | |
| `output.svg.fixed_size` | bool | `false` | include width/height attributes |
| `output.svg.adobe_compatibility_mode` | bool | `false` | disables options Adobe Illustrator cannot import |
| `output.draw_style` | `fill_shapes` \| `stroke_shapes` \| `stroke_edges` | `fill_shapes` | stroke-the-shape vs stroke-the-edge are documented as subtly different |
| `output.shape_stacking` | `cutouts` \| `stacked` | `cutouts` | cut-outs vs stacked overlap |
| `output.group_by` | `none` \| `color` \| `parent` \| `layer` | `none` | `color` interacts with `shape_stacking` |
| `output.parameterized_shapes.flatten` | bool | `false` | flatten detected circles/ellipses/rects/triangles/stars to curves (i.e. the *inverse*: they are kept as parameterized shapes unless flattened) |
| `output.curves.allowed.quadratic_bezier` | bool | `true` | |
| `output.curves.allowed.cubic_bezier` | bool | `true` | |
| `output.curves.allowed.circular_arc` | bool | `true` | |
| `output.curves.allowed.elliptical_arc` | bool | `true` | documented fallback sequences replace disallowed types with allowed ones |
| `output.curves.line_fit_tolerance` | float, 0.001–1.0 px | `0.1` | max distance between curve and its line approximation when curve types are disallowed; UI presets documented as Coarse 0.30 / Medium 0.1 / Fine 0.03 / Super Fine 0.01 px (source: https://docs.vectorizer.ai/api/outputOptions) **[High]** |
| `output.gap_filler.enabled` | bool | `true` | works around white-line rendering bugs common in vector viewers |
| `output.gap_filler.clip` | bool | `false` | |
| `output.gap_filler.non_scaling_stroke` | bool | `true` | |
| `output.gap_filler.stroke_width` | float, 0.0–5.0 | `2.0` | |
| `output.strokes.non_scaling_stroke` | bool | `true` | (when draw_style is stroke_*) |
| `output.strokes.use_override_color` / `override_color` | bool / `#RRGGBB` | `false` / `#000000` | |
| `output.strokes.stroke_width` | float, 0.0–5.0 | `1.0` | |
| `output.size.scale` | float, 0–1000 | — | takes precedence over width/height |
| `output.size.width` / `height` | float, 0–1e12 | — | other dimension auto-computed to preserve aspect |
| `output.size.unit` | `none` \| `px` \| `pt` \| `in` \| `cm` \| `mm` | `none` | physical units interact with DPI params |
| `output.size.aspect_ratio` | `preserve_inset` \| `preserve_overflow` \| `stretch` | `preserve_inset` | |
| `output.size.align_x` / `align_y` | float, 0–1 | `0.5` | for preserve_* rules |
| `output.size.input_dpi` / `output.size.output_dpi` | float, 1–1e6 | from file | |
| `output.dxf.compatibility_level` | `lines_only` \| `lines_and_arcs` \| `lines_arcs_and_splines` | `lines_and_arcs` | |
| `output.bitmap.anti_aliasing_mode` | `anti_aliased` \| `aliased` | `anti_aliased` | PNG output only |

**Interactive (web app) controls** — feature flags read from the official web app page (https://docs.vectorizer.ai/api/outputOptions, page JS) **[High for existence, algorithm internals unknown]:** corner control, symmetry control, parameterized-shape control, repeat (automatic repeated shapes) control, geometry-model control, region editing, background removal — all enabled; a separate "curve control" flag exists but is disabled on that page. Marketing/docs descriptions also name: Vector Graph (shared shape boundaries, no slivers), full-shape fitting, adaptive simplification, sub-pixel precision, palette auto-detection. **Exact algorithms behind these are not published [Unknown].**

**Pricing** (https://vectorizer.ai/pricing, fetched 2026-12-04) **[High]:** Web app unlimited $9.99/month; API credits $0.05–$0.20/credit depending on volume (50 credits/$9.99 → 100,000 credits/$4,999), rollover up to 5× monthly; preview results 0.200 credits; free `test` mode for integration.

**Key takeaway:** Vectorizer.AI is the only competitor exposing *output-curve-type policy*, *gap-filler rendering fix*, *shape-stacking semantics*, *parameterized-shape retention*, and *palette snap/remap with tolerance* as first-class API parameters.

---

### 2.2 Ideogram Vector (Ideogram API v2) — async native-SVG model

**Positioning:** generative model (`ideogram-vector-1`) with two SVG endpoints: prompt→SVG and image→SVG. Docs are AI-agent-first (`llms.txt`, `.md` suffixes, MCP server). Tier 1, high confidence.

**Endpoints** (source: https://developer.ideogram.ai/v2/api-reference/vectors/image-to-svg.md and .../generate-svg.md, fetched 2026-12-04) **[High]**

- `POST https://api.ideogram.ai/v2/svg/vectorize/ideogram-vector-1` — `multipart/form-data`, converts a raster image to SVG **asynchronously** (returns `generation_id`; poll the shared generations endpoint; webhook supported)
- `POST https://api.ideogram.ai/v2/svg/generate/ideogram-vector-1` — prompt → SVG, also async
- Partner endpoints: `POST /v2/svg/generate/gpt-image-2-6-flare` and `.../sunburst` (OpenAI GPT Image 2.6, with `quality` and `thinking_level`) — source: https://developer.ideogram.ai/ideogram-api/models.md **[High]**
- Auth: `Api-Key` header
- SVG results have `object_type: svg.generation` with `url`, `asset_id`, `mime_type`, `width`, `height` **[High]**

**Verified parameters — image→SVG (vectorize)** **[High]**

| Parameter | Type / range | Default | Notes |
|---|---|---|---|
| `image` | file (multipart) | — | JPEG/PNG/WEBP, at most 50 MB |
| `image_asset_identifier` | AssetIdentifier | — | alternative to file upload |
| `mode` | enum: `simple` \| `detailed` \| `auto` | **[Unknown — page does not state a default]** | simple = fewer shapes; detailed = preserves fine detail; auto = picks per image |
| `shape_density` | float, 1–16 (fractional allowed) | **[Unknown]** | relative shape-detail level, *not* a shape count |
| `color_variety` | float, 1–8 (fractional allowed) | **[Unknown]** | relative color-variety level, *not* a color count |
| `use_gradient` | bool | **[Unknown]** | when false, every shape is one flat color |
| `private` | bool | outputs private by default; enterprise always private | |
| `target_collection_id` | URL-safe base64 string | — | writable destination collection |
| `webhook_url` | HTTPS URL | — | JSON POST on completion, **Ed25519-signed**, JWKS at `https://api.ideogram.ai/v1/.well-known/jwks.json`; rejects private/loopback/metadata hosts |
| `dry_run` (query) | bool, default `false` | — | validates + prices without generating; returns a `PriceQuote` object |

**Verified parameters — prompt→SVG (generate)** **[High]**

| Parameter | Type | Notes |
|---|---|---|
| `prompt` | string, required | |
| `image_asset_identifiers` | list of AssetIdentifier | up to 5 image references; first is primary source |
| `images` | files | multipart alternative; same priority rule |
| `aspect_ratio` | enum | **values [Unknown] — not stated on the page** |
| `quality` | enum | `low` \| `medium` \| `high` (per models.md) **[High]** |
| `num_images` | integer | |
| `seed` | integer | reproducibility |
| `use_gradient`, `private`, `target_collection_id`, `webhook_url`, `dry_run` | as above | |

**Error/billing surface** **[High]:** 402/429 responses carry `reject_reason` ∈ {`insufficient_funds`, `subscription_required`, `daily_limit`, `priority_credit_required`, `inflight_limit`, `feature_limit`, `app_user_limit`}, plus `max_inflight_requests` and `task_completion_speed` (`fast`/`slow`) — i.e. explicit queue/throughput semantics.

**Pricing for the vector endpoints:** **[Unknown]** — Ideogram's model price table (https://developer.ideogram.ai/ideogram-api/models.md, "rates … on November 15, 2026") lists image models but **not** Ideogram Vector 1; the live pricing page (https://ideogram.ai/api-pricing) is JavaScript-rendered and did not yield a table to our fetcher. The documented mechanism to obtain an exact price is `dry_run` → `PriceQuote`.

**Key takeaway:** the two controls no one else has in this exact form: a **1–16 shape-density scalar** and a **1–8 color-variety scalar** (relative, fractional-friendly), plus a **flat-color vs gradient switch**, delivered through a production-grade async + signed-webhook + dry-run-quote API.

---

### 2.3 Recraft — vector generation + vectorizer tool, priced per call

**Positioning:** image generation API with native `_vector` model variants, plus a separate raster→SVG vectorize tool (two quality tiers). Docs: official Mintlify at https://www.recraft.ai/docs (Tier 1). Tier 1, high confidence.

**Vectorize endpoint** (source: https://www.recraft.ai/docs/api-reference/tools/vectorize.md, fetched 2026-12-04) **[High]**

- `POST https://external.api.recraft.ai/v1/images/vectorize`
- Request parameters:

| Parameter | Type / default | Notes |
|---|---|---|
| `image_url` | string, **required in JSON** | URL or data URL |
| `file` | file, **required in multipart** | local upload |
| `version` | string, default `v1` | `v1` = standard vectorizer ($0.01/request); `v1_pro` = "Vectorizer Pro, cleaner SVGs with smooth curves, straight lines and sharp corners" ($0.04/request) |
| `shape_stacking` | string, default `hierarchical` | `hierarchical` = layered, lower shapes stay whole and partly covered; `cut_out` = no overlap, every visible region is one shape (documented for plotters, vinyl cutters, screen printing) |
| `response_format` | string, default `url` | `url`, `b64_json`, `multipart` |
| `zdr` | bool | zero data retention |

- Input limits: PNG/JPG/WEBP, under 20 MB, up to 16 MP, side lengths 256–4096 px **[High]**
- Optional pre-step: `POST /v1/images/remove-background` ($0.01) — documented as "cut out the subject before vectorizing" **[High]**

**Vector generation (prompt → SVG)** (source: https://www.recraft.ai/docs/api-reference/models/recraft-v4-1.md) **[High]**

| Variant `model` | Output | Price/image |
|---|---|---|
| `recraftv4_1_vector` | Vector, SVG | $0.08 |
| `recraftv4_1_pro_vector` | Vector, SVG (2K) | $0.30 |
| `recraftv4_1_utility_vector` / `_utility_pro_vector` | Vector, SVG | $0.08 / $0.30 |
| (V3/V4/V4-Styles also have `_vector` variants; e.g. `V4 Styles Vector` $0.05, `V4 Vector` $0.08) | | |

Generation parameters relevant to SVG quality **[High]**: `prompt` (≤10,000 chars), `size` (aspect or exact), `n` (1–6), `style_id`, `style_reference_urls` (up to 10 URLs), `style_match` (`flexible`|`precise`), `random_seed`, `controls.colors` (preferred colors, e.g. `[{"rgb":[255,102,0]}]`), `controls.background_color`, `response_format`. Vector output is always SVG (`image_format` ignored). V4.1 does **not** support `negative_prompt`, curated `style`, `text_layout`, `artistic_level`, `no_text` **[High]**.

**Pricing mechanics** (https://www.recraft.ai/docs/api-reference/pricing.md) **[High]:** prepaid units, $1 = 1,000 units, no expiry, no free units; every response reports `credits` used. Vectorize = 10 units ($0.01), Vectorizer Pro = 40 units ($0.04).

**Key takeaway:** Recraft is the only competitor selling a **two-tier vectorizer quality ladder** ($0.01 vs $0.04) and a documented **`cut_out` vs `hierarchical` stacking contract aimed at physical production** (cutters/printers), plus brand-color inputs (`controls.colors`) on the generative path.

---

### 2.4 Adobe Illustrator — Image Trace + Text to Vector Graphic

**Positioning:** incumbent desktop tool: (a) classic deterministic Image Trace with sliders, (b) Firefly-powered Text to Vector Graphic. No public API for either (Ideogram is available *inside* Illustrator as a plugin, but that is Ideogram's model). Sources are Adobe help pages read via Wayback Machine (direct fetch = 403). Tier 1 content, Tier 3 delivery.

**Image Trace panel options** (source: https://helpx.adobe.com/illustrator/desktop/manage-objects/traces-mockups-symbols/image-trace-panel-options.html, Wayback capture 2025-11-26, https://web.archive.org/web/20251126022927/…) **[High]**

- **Presets:** Auto-Color (AI analyzes the source and applies settings it determines best — panel-only), High Color (photorealistic, thousands of colors), Low Color (simplified photorealistic), Grayscale, Black and White, Outline (black outlines/strokes), plus a `Preset` switch between "enhanced and legacy versions" and a `Manage Presets` dialog.
- **View:** trace result / source image / with outlines; press-and-hold source comparison.
- **Mode:** `Color` (shows Colors slider or color-group dropdown depending on Palette), `Grayscale` (Grays slider), `Black and White` (**Threshold** slider: lighter→white, darker→black).
- **Palette:** `Automatic` (switches between limited palette and full tone; Colors slider 0=simplicity … 100=accuracy), `Limited` (small color set; Color slider reduces count), `Full Tone` (entire color set; Color slider = pixel variability within each fill region, 100% = more paths/smaller areas, 0% = fewer/larger areas), `Document Library` (exact colors from a Swatches color group).
- **Advanced options:**
  - `Paths` — distance between traced shape and original pixel shape; lower = looser fitting, higher = tighter fitting. *(numeric range not stated on the page → **[Unknown]**; slider range is 0–100 in the product but we did not verify that from this source)*
  - `Corners` — emphasis on corners / likelihood a sharp bend becomes a corner point; higher = more corners.
  - `Noise` — area in pixels ignored while tracing; higher = less noise. Adobe's own guidance: **20–50 for high-res images, 1–10 for low-res** **[High]**.
  - `Method` — `Abutting` (cutout paths, edges exactly abut) vs `Overlapping` (stacked paths, each overlaps the next).
  - `Create` — `Fills`; `Strokes` (max feature width that can be stroked; larger features become outlined areas); `Gradients` (detects/traces linear gradients; supported for High/Low Fidelity Photo presets or Mode=Color/Grayscale with Palette=Automatic/Full Tone; **`Smooth` slider** controls gradient smoothness; gradient editing after Expand); `Shapes` (detects circles, squares, rectangles as **live shapes**; isolated perfect shapes only; slightly rotated rectangles less accurate; enhanced presets support it except High Fidelity Photo).
  - `Options` — `Snap Curves To Lines` (replaces slightly curved lines with straight lines; snaps near-0°/near-90° lines to absolute 0°/90°); `Transparency` (prevents transparent background being traced as white); `Ignore Color` (color-picker to exclude a color; unavailable when Mode=Grayscale + Method=Overlapping).
  - `Info` — live counts of **Paths, Anchors, Colors** in the result.
  - `Auto Grouping` — organizes paths into logical groups (visible after Expand).
- Actions: `Expand` (convert to editable paths), `Preview`, `Trace`.

**Image Trace presets guidance** (source: same help tree, `image-trace-presets.html`, page states "Last updated Oct 25, 2026"; read via Wayback) **[High]**: per-use-case recommendations (cartoons, brush/pencil strokes, 1-color stencils, photorealistic, posterized/pop-art, gradient-filled artwork, mechanical drawings/maps, low-resolution). Notable documented trade-offs: "Higher Paths values add detail but reduce path smoothness. The trace result also shifts slightly down and to the right of its original position, and this can't be corrected." Panel "can handle hundreds of thousands of colors, compared to the 256-color limit of the older Live Trace". Gradient artwork: "Pre-processing the source image in Photoshop to remove gradients usually produces better vectorization results than tracing gradient-heavy artwork directly."

**Text to Vector Graphic** (source: https://helpx.adobe.com/illustrator/using/text-to-vector-graphic.html → served as "Generate scenes, subjects, and icons", page states "Last updated Dec 16, 2025"; read via Wayback) **[High]**

- Entry: rectangle + Contextual Task Bar → `Generate Vectors`; also `Object > Generative`, Properties Quick Actions, Control panel, right-click.
- Model choice: Firefly dropdown → Adobe models or **Partner models** (partner outputs = only one variation; Style Reference unavailable for partner models).
- Prompt field with `Suggestions` toggle and `Prompt Inspiration`.
- **Content type:** `Scene` (entire vector scene) | `Subject` (high detail, no background) | `Icon` (low detail, no background, for icon sets/logos).
- **Detail:** slider controlling level of detail in output.
- **Style Reference:** `Auto` (match surrounding vector objects/image) or `Choose asset` (pick a specific object); **Effects**: preset effects (multi-select, `Clear all`).
- **Color and Tone:** `Color Presets`; `No. of colors` (Auto or a number); **`Specify Colors`: up to 12 specified colors** (edit/remove per color).
- Output: multiple **Variations** in Properties panel; first variation lands on canvas as a `Generative Object` (replaces the selected rectangle); `Generative Object` layer in Layers panel; variation arrows in Contextual Task Bar; manage via Generated Variations panel; `generate similar variations without text prompts` available.

**Key takeaway:** Adobe's differentiators are (a) the **Abutting vs Overlapping method contract** (equivalent to cut-outs vs stacking, but expressed as path topology), (b) **live-shape detection** (circles/squares/rectangles), (c) **gradient tracing with a Smooth slider**, (d) **Specify Colors ≤ 12 brand colors**, (e) the **Info paths/anchors/colors live counter** (a certificate-before-export pattern), and (f) the **Scene/Subject/Icon content-type taxonomy** for generation.

---

### 2.5 Figma Vectorize — one-click in-canvas vectorization

**Positioning:** AI raster→vector inside the design tool, minimal controls, output is native editable Figma vector layers (not a downloadable parameterized SVG API). Tier 1 for existence and controls; no public API parameters exist.

**Official help article** (source: https://help.figma.com/hc/en-us/articles/38031452710807-Generate-and-edit-vectors-with-Figma-AI — the slug `Convert-static-images-to-vector-layers` 301-redirects to it; fetched 2026-12-04) **[High]**

- Workflow: select image layer → secondary toolbar `More` → `Vectorize` (Figma Design / Figma Draw / Figma Slides); Figma Buzz: `Edit` → `Vectorize`. "Depending on the complexity of the image, the vectorization process may take a few seconds."
- **Recolor settings (post-vectorization):**
  - `Full color` — retains original colors; **`Number of colors`** setting.
  - `Grayscale` — **`Number of grays`** setting.
  - `Black and white` — two-tone; **`Threshold`** setting controls which parts become black vs white.
- Official pre-processing advice: "Complex or low-resolution images may not vectorize well. Using `Remove background` or `Boost resolution` before vectorizing may improve your results."
- Same article covers `Generate vectors with the Figma agent` (prompt + reference images → editable strokes/fills with organized layer structure, live on canvas).
- Availability: Starter, Professional, Education, Organization, Enterprise plans; Figma Design/Draw/Slides/Buzz; requires edit access; **Figma AI credit system** shared across features. **[High]**

**Official blog** (source: https://www.figma.com/blog/introducing-vectorize/, dated **February 4, 2026**, fetched 2026-12-04) **[Medium–High]**

- "Vectorize, our new AI image editing tool in Figma Design and Figma Draw… In one click, you can bring an image straight into the Figma canvas and convert it into an editable vector."
- Part of the AI image-editing toolkit: Remove background, Erase object, Expand image.
- Documented use cases: raster drawings → vectors (with a **Recolor slider** to simplify into a manageable set of colors/shapes, then Figma variables for palette), hand-drawn lettering → editable logo (bounding boxes, per-letter point editing), texture overlays.
- Also available in Slides and Buzz (beta). Full-seat users on Professional/Organization/Enterprise with AI enabled. AI actions use credits.

**API parameters:** none published — Figma does not expose Vectorize programmatically (as of access date) → all API-level values **[Unknown / not applicable]**. Internal algorithm, shape limits, curve policy: **[Unknown]**.

**Key takeaway:** Figma's model is *opinionated minimalism*: three recolor modes (color count / gray count / threshold) and nothing else, relying on pre-steps (background removal, upscaling) rather than trace parameters. It validates the market need for **post-hoc recolor modes applied after vectorization** — a pattern we partially have (palette enforcement) but without grayscale/threshold modes.

---

## 3. Cross-competitor comparison matrix — SVG-quality controls

Legend: ✅ = exposed as a user control, ⚠️ = partial/indirect, ❌ = not exposed, ❓ = no public surface (unknown internals). "Us" = this codebase as of access date.

### 3.1 Color controls

| Control | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| Max/fixed color count | ✅ `processing.max_colors` 0–256 | ✅ `color_variety` 1–8 (relative) | ❌ (vectorize); ⚠️ prompt `controls.colors` on generate | ✅ Colors slider / Limited palette | ✅ Number of colors | ✅ `color_mode` max/exact + `color_count` ≤256 |
| Palette snap with tolerance | ✅ `processing.palette` `~ tolerance` 0–2.0 | ❌ | ❌ | ⚠️ Automatic/Limited/Full Tone only | ❌ | ⚠️ ΔE-based merging, but no user target palette |
| Palette remap (color A→B) | ✅ `-> remapped` | ❌ | ❌ | ⚠️ via Recolor Artwork after trace | ⚠️ via Figma variables after | ❌ |
| Remove colors by specification | ✅ transparent palette entries | ❌ | ❌ | ✅ Ignore Color (picker) | ❌ | ❌ |
| Brand/preferred colors input | ⚠️ palette snap only | ❌ | ✅ `controls.colors` + `background_color` (generate) | ✅ Specify Colors ≤12 (generate) / Document Library palette (trace) | ❌ | ❌ |
| Grayscale / B&W / threshold mode | ❌ (palette can force 2 colors) | ❌ | ❌ | ✅ Mode = Grayscale / Black and White + Threshold | ✅ Grayscale + Number of grays; B&W + Threshold | ❌ |
| Gradient output control | ❌ (n/a — tracing) | ✅ `use_gradient` bool | ⚠️ model decides | ✅ Gradients detect + Smooth slider | ❌ | ⚠️ prompt says use gradients; no on/off, no certificate metric |

### 3.2 Geometry & curve controls

| Control | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| Shape detail / density scalar | ⚠️ min_area_px + line_fit_tolerance | ✅ `shape_density` 1–16 | ❌ | ✅ Paths slider (+ Noise) | ❌ | ⚠️ `detail_preservation` enum + internal `simplify_eps` (not user-exposed as scalar) |
| Minimum shape area | ✅ `processing.shapes.min_area_px` 0–100 | ❌ | ❌ | ✅ Noise slider (px area, guidance 20–50 hi-res / 1–10 lo-res) | ❌ | ⚠️ internal `min_area` in `TraceConfig` only |
| Curve-type policy (quad/cubic/arc allowed) | ✅ four booleans + documented fallbacks | ❌ | ❌ | ❌ | ❌ | ❌ (Bézier only) |
| Line-fit tolerance | ✅ 0.001–1.0 px + 4 named presets | ❌ | ❌ | ⚠️ Paths slider (same direction, no px units) | ❌ | ❌ |
| Corner emphasis | ✅ corner control (web UI) | ❌ | "sharp corners" claimed for `v1_pro` only | ✅ Corners slider + Snap Curves To Lines | ❌ | ⚠️ `corner_angle_deg` in `TraceConfig`, not exposed |
| Noise / speckle removal | ✅ min_area_px | ❌ | ❌ | ✅ Noise slider | ❌ | ⚠️ internal `min_area` |
| Parameterized shape retention (circle/rect/…) | ✅ kept by default, `flatten` to disable | ❌ | ❌ | ✅ Shapes → live shapes | ❌ | ❌ (all Bézier) |
| Symmetry detection/modelling | ✅ symmetry control (web UI) | ❌ | ❌ | ❌ | ❌ | ❌ |
| Repeated-shape detection (repeat control) | ✅ repeat control (web UI) | ❌ | ⚠️ `<use>`/symbols encouraged by our prompt only | ❌ | ❌ | ⚠️ prompt-level only |

### 3.3 Structure, stacking & grouping

| Control | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| Shape stacking mode | ✅ `cutouts` / `stacked` | ❌ | ✅ `hierarchical` / `cut_out` | ✅ Method: Abutting / Overlapping | ❌ | ❌ (tracer output fixed) |
| Grouping mode | ✅ `group_by` none/color/parent/layer | ❌ | ❌ | ✅ Auto Grouping | ⚠️ Figma layers native | ⚠️ `semantic_grouping` prompt flag + `semantic.py` scene tree, no output param |
| Shared boundaries (no slivers/gap fix) | ✅ Vector Graph (docs) + Gap Filler params | ❌ | ❌ | ⚠️ Abutting method | ❌ | ❌ |
| White-line seam rendering fix | ✅ `output.gap_filler.*` (4 params) | ❌ | ❌ | ❌ | ❌ | ⚠️ internal `seam_stroke_px` in `TraceConfig`, not exposed/certified |

### 3.4 Rendering, compatibility & output

| Control | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| SVG version attribute | ✅ 1.0/1.1/tiny-1.2 | ❌ | ❌ | ❌ | ❌ | ⚠️ `svg-editor` export sets `version="1.1"` only |
| Fixed size vs scalable root | ✅ `fixed_size` | ❌ | ❌ | ❌ | ❌ | ❌ (browser profile sets `preserveAspectRatio` only) |
| Adobe Illustrator compatibility mode | ✅ `adobe_compatibility_mode` | ❌ | ❌ | n/a (is Adobe) | ❌ | ❌ |
| Draw style fill vs stroke outlines | ✅ 3 modes | ❌ | ❌ | ✅ Create Fills / Strokes (+ max strokable width) | ❌ | ❌ |
| Non-scaling strokes | ✅ `non_scaling_stroke` (strokes + gap filler) | ❌ | ❌ | ❌ | ❌ | ❌ |
| Physical units / DPI output | ✅ pt/in/cm/mm + input/output DPI | ❌ | ❌ | ⚠️ Illustrator documents generally | ❌ | ❌ |
| Multi-format export (EPS/PDF/DXF/PNG) | ✅ 5 formats (+DXF compat levels) | ❌ (SVG only) | ❌ (SVG only) | ⚠️ Illustrator export presets | ⚠️ Figma export | ❌ (svg/raw/project JSON only) |
| Aspect-ratio fitting rules | ✅ preserve_inset/overflow/stretch + align | ❌ | ⚠️ `size` aspect/exact on generate | ❌ | ❌ | ⚠️ preprocessing profiles handle input, not output fit |

### 3.5 Generation-side controls (prompt layer)

| Control | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| Prompt → native SVG | ❌ (tracing only) | ✅ generate endpoint, ≤5 image refs, quality low/medium/high, seed | ✅ `_vector` variants, ≤10k prompt, n 1–6, seed | ✅ Text to Vector: Scene/Subject/Icon + Detail slider | ✅ Figma agent (prompt + references) | ✅ image→SVG via VLM prompt (`prompting.py`) |
| Style reference images | ❌ | ✅ up to 5 refs | ✅ up to 10 `style_reference_urls`, `style_match` flexible/precise, `style_id` | ✅ Style Reference (Auto/Choose asset) + Effects presets | ⚠️ agent references | ❌ |
| Color inputs on generation | ❌ | ❌ | ✅ `controls.colors`, `controls.background_color` | ✅ Color Presets, No. of colors, Specify Colors ≤12 | ❌ | ❌ |
| Deterministic seed | ❌ | ✅ `seed` | ✅ `random_seed` | ❌ | ❌ | ⚠️ `seed` capability flag exists in `Capabilities` but not surfaced in settings |

### 3.6 Workflow, QA & certificate-adjacent surfaces

| Surface | Vectorizer.AI | Ideogram | Recraft | Adobe | Figma | Us |
|---|---|---|---|---|---|---|
| Pre-flight price/quote before spend | ✅ free `test` mode + `X-Credits-Calculated` | ✅ `dry_run` → `PriceQuote` | ⚠️ fixed published prices, credits in response | ❌ | ❌ | ❌ |
| Cheap preview before production | ✅ `preview` mode 0.2 credits + later discounted upgrade via token/receipt | ❌ | ❌ | ⚠️ live Preview toggle in panel (free, local) | ⚠️ instant in-canvas result | ❌ |
| Live result counters (paths/anchors/colors) | ⚠️ downloadable result only | ❌ | ❌ | ✅ Info section (Paths/Anchors/Colors) | ❌ | ✅ `ArtifactCertificate` (stronger: measured post-assurance) |
| Async + signed webhook delivery | ⚠️ synchronous HTTP (long-lived) | ✅ async + Ed25519-signed webhook + JWKS | ⚠️ synchronous | n/a | n/a | ⚠️ streaming SSE with cancellation; no webhook |
| Reproducibility/provenance | ⚠️ image tokens, receipts | ✅ seed + generation_id | ✅ seed + credits per response | ❌ | ❌ | ✅ provenance metadata + settings digest + replay (`provenance.py`, `replay.py`) |
| Embedded measured certificate in file | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ (unique to us) |
| Accessibility semantics (title/desc/role) | ❌ | ❌ | ❌ | ⚠️ Illustrator has separate accessible-content tooling, not in trace output | ❌ | ✅ guaranteed `role`/`title`/`desc` |
| Security sanitization of output | ⚠️ vendor-side | ⚠️ vendor-side | ⚠️ vendor-side | n/a | n/a | ✅ explicit allow-list sanitizer on every stage |

**Where we already lead:** measured certificate + provenance + replay, deterministic palette enforcement with ΔE reporting, sanitizing security boundary, accessibility guarantee, fidelity diagnostics. **Where we lag:** every geometry/curve policy row, stacking/grouping rows, gap-filler, multi-format/physical output, brand-color targeting, density/variety scalars, pre-flight quoting, style references.

---

## 4. Prioritized gap list — "cutting-edge features we don't have"

Value = user/business impact if shipped. Difficulty = engineering effort against this codebase. Mapping: **(a) prompt layer** (`prompting.py`, `scene.py`, provider settings) · **(b) post-processing engine** (`tracer.py`, `optimization.py`, `palette.py`, `validation.py`, `fidelity.py`) · **(c) UI control** (frontend settings/certificate panels) · **(d) certificate/QA** (`artifact.py`, `assurance.py`, `accessibility.py`, tests).

| # | Gap (who has it) | Value | Difficulty | Mapped to | Notes |
|---|---|---|---|---|---|
| G1 | **Gap Filler / seam fix as a visible, tunable option** (Vectorizer.AI: `output.gap_filler.enabled/clip/non_scaling_stroke/stroke_width`) | **High** | **Low** | (b)(c)(d) | `tracer.py` already has `seam_stroke_px`; today it is an internal constant per profile. Expose on/off + width, and certify seam presence (count of sub-pixel white gaps) in the certificate. White-line seams are the #1 visible defect of traced SVGs in viewers. |
| G2 | **Shape-stacking contract: cut-outs vs stacked/hierarchical** (Vectorizer.AI `cutouts/stacked`; Recraft `hierarchical/cut_out`; Adobe Abutting/Overlapping) | **High** | **Medium** | (b)(c)(d) | Physical production (cutters/printers) needs non-overlapping cut-outs; editors often prefer whole underlying shapes. Add a setting; certificate should report overlap ratio and "every visible region = one shape" conformance. |
| G3 | **Brand/target palette with tolerance + remap** (Vectorizer.AI `processing.palette` `->`/`~`; Adobe Specify Colors ≤12; Recraft `controls.colors`) | **High** | **Medium** | (b)(c)(d) | `palette.py` already enforces counts in CIELAB with ΔE reporting. Add a *target palette* mode: snap within tolerance, optional A→B remap, report ΔE-to-target (mean/max) in `PaletteReport`. This is the feature brand/design teams pay for. |
| G4 | **Shape-density / color-variety scalars** (Ideogram `shape_density` 1–16, `color_variety` 1–8; Adobe Detail/Paths sliders) | **High** | **Low** | (a)(b)(c) | Map to `GenerationSettings` → tracer `simplify_eps`/`min_area`/`colors` and to prompt wording. Relative fractional-friendly scales match how both competitors chose to expose complexity — better than our current discrete `detail_preservation` enum alone. |
| G5 | **Curve-type policy + line-fit tolerance** (Vectorizer.AI four booleans + `line_fit_tolerance` 0.001–1.0 px with named presets) | **High** | **Medium** | (b)(c)(d) | Our tracer emits cubic Béziers only. Allowing "straight lines only" (logos/technical), "quadratic+cubic" (web), "arcs allowed" (mechanical) is a genuine differentiator; certificate records allowed types + measured max deviation. |
| G6 | **Grayscale / black-and-white-threshold output modes** (Figma Recolor modes; Adobe Mode=Grayscale/B&W+Threshold) | **Medium** | **Low** | (b)(c)(d) | Post-process: luminance remap of enforced palette; threshold as a single scalar. Certificate reports mode + threshold used. Cheap to build on `palette.py` + `artifact.py`. |
| G7 | **Draw style: fill shapes vs stroke outlines** (Vectorizer.AI 3 modes; Adobe Create Strokes + max strokable width) | **Medium** | **Medium** | (b)(c) | Line-art/sketch segment wants stroke output; today our tracer always fills. Requires stroke-width estimation from feature width — Adobe documents exactly this semantics ("features larger than the maximum width become outlined areas"). |
| G8 | **Parameterized shape retention (circle/ellipse/rect/star as native elements)** (Vectorizer.AI keep-by-default + `flatten`; Adobe Shapes → live shapes) | **High** | **High** | (b)(c)(d) | Post-fit pass: detect near-circular/rectangular subpaths (RANSAC-style fit under residual threshold), replace with `<circle>/<rect>/<ellipse>`; certificate counts parameterized shapes. Improves editability dramatically — this is what "editable SVG" means to designers. |
| G9 | **Output grouping modes** (Vectorizer.AI `group_by` none/color/parent/layer; Adobe Auto Grouping) | **Medium** | **Low–Medium** | (b)(c)(d) | We have `semantic.py` scene tree and prompt-level grouping; add a deterministic regroup pass (by fill color / by depth / by draw order) and expose it; certificate reports group count and depth. |
| G10 | **Multi-format + physical-size export** (Vectorizer.AI SVG/EPS/PDF/DXF/PNG + units/DPI + SVG version + `fixed_size` + Adobe-compat) | **High** (for print/dev hand-off) | **Medium–High** | (b)(c)(d) | Phase 1: SVG version, `fixed_size`, physical units + DPI metadata, `adobe_compatibility_mode`-style "strict subset" profile in `exporting.py`. Phase 2: DXF (line/arc/spline compat levels) — Vectorizer.AI's DXF ladder shows the shape of the problem. EPS/PDF later. |
| G11 | **Pre-flight dry-run: validate settings + estimated cost/size before running** (Ideogram `dry_run`→`PriceQuote`; Vectorizer.AI free `test` mode + `X-Credits-Calculated`) | **Medium** | **Low** | (d) | We have no billing, but the *shape* transfers: a `POST /generations/dry-run` that runs sanitizer + palette feasibility + estimated node/byte budget and returns a quote-like report. Prevents wasted model runs; fits our assurance philosophy. |
| G12 | **Cheap preview tier before full run** (Vectorizer.AI `preview` 0.2 credits with watermark + discounted upgrade; Adobe free local Preview) | **Medium** | **Medium** | (c)(d) | A "preview take" = reduced `max_output_tokens` + lower-resolution preprocessing + certificate flagged `preview`, upgradeable to full run reusing the stored reference (mirrors Vectorizer.AI's token/receipt model). |
| G13 | **Style reference images for vector output** (Recraft up to 10 refs + `style_match`; Ideogram ≤5 refs; Adobe Style Reference + Effects) | **High** (differentiates our generative path) | **Medium** | (a)(c) | `Capabilities`/providers already pass images; add explicit style-reference slots in `GenerationSettings`, prompt assembly in `prompting.py`, and UI chips. |
| G14 | **Post-hoc recolor modes (color count / gray count / threshold) as a single UI control** (Figma) | **Medium** | **Low** | (b)(c) | Figma's three-mode Recolor is the minimal viable version of G3+G6. Ship G6 first (grayscale/threshold) as the quick win; keep target-palette (G3) as the premium version. |
| G15 | **Corner control + Snap-Curves-To-Lines** (Vectorizer.AI corner control; Adobe Corners slider + Snap Curves To Lines) | **Medium** | **Medium** | (b)(c)(d) | `tracer.py` has `corner_angle_deg` already; expose it. "Snap near-0°/90° lines to absolute 0°/90°" is a cheap deterministic pass (`optimization.py`) with clear value for UI/technical art; certify the number of snapped segments. |
| G16 | **Region re-editing / partial re-vectorization** (Vectorizer.AI region edit: merge into neighbor, per-region retrace) | **High** | **High** | (b)(c) | Largest UI investment: select region → re-run tracer on crop → splice back with overlap blending. Our `continuation.py` merge logic and `replay.py` events are a head start. |
| G17 | **Symmetry / repeat detection** (Vectorizer.AI symmetry + repeat controls) | **Medium** | **High** | (b)(c) | Detect reflectional/rotational symmetry in traced contours, emit `<use transform>` mirrors; certificate reports compression gain (bytes with/without `<use>`). |
| G18 | **WCAG hardening: `aria-labelledby` wiring, `focusable="false"`, per-group `<title>`** (gap vs W3C/WCAG expectations, not vs a specific competitor) | **Medium** | **Low** | (b)(d) | `accessibility.py` adds `role`/`title`/`desc` today. Add: give `<title>` an `id` and set `aria-labelledby="id"` on root; `focusable="false"` for SVG in IE/legacy; optional per-semantic-group `<title>` children driven by `semantic.py` names. |
| G19 | **CIEDE2000 ΔE in certificate/fidelity** (industry-standard color difference; we use CIE76) | **Medium** | **Low** | (d) | `artifact.py::delta_e` is CIE76 with a documented ~2.3 JND note. Add ΔE2000 alongside (keep CIE76 for continuity), report both; palette merge decisions can stay CIE76 for speed but certificate should quote ΔE2000. |
| G20 | **Fidelity metrics upgrade: multi-scale SSIM + edge metric** (we have single-scale 384² grayscale SSIM + histogram) | **Medium** | **Low** | (d) | `fidelity.py` computes global SSIM at 384×384. Add 2-scale SSIM (downsample + full) and an edge-density comparison (Sobel) — cheap, and matches what reviewers actually notice in vector reproductions. |
| G21 | **Async job + signed webhook delivery** (Ideogram async + Ed25519 webhook + JWKS) | **Medium** (long runs) | **Medium** | (c)(d) | Our streaming SSE covers interactive use; webhook + `generation_id` polling covers integrations. Signed payloads (we already do digests in `provenance.py`) map naturally. |
| G22 | **Duplicate/collinear path merging + viewBox normalization** (SVGO parity: `mergePaths`, `cleanupNumericValues`, etc.) | **Medium** | **Low** | (b)(d) | `optimization.py` removes unused defs and rounds numbers but has no path-merge pass; `validation.py` doesn't require `viewBox`. Add: merge same-fill overlapping/adjacent paths (with pixel-diff guard), enforce `viewBox` presence + ratio match to width/height, both certified. |

**Sequencing recommendation:** quick wins (G1, G4, G6, G9-partial, G11, G18, G19, G20, G22) → high-value medium (G2, G3, G5, G13, G14, G15) → strategic bets (G7, G8, G10, G12, G16, G17, G21).

---

## 5. Concrete recommendations for this codebase

### 5.1 Prompt layer — `prompting.py`, `scene.py`, `GenerationSettings`

1. **Add density/variety vocabulary to mode guidance** (G4). Extend `MODE_GUIDANCE` so `precision`/`illustration`/`photo` describe shape density and color variety in the same relative terms Ideogram exposes (fewest/simplest → finest), and thread a new `shape_density: float | None (1–16)` + `color_variety: float | None (1–8)` through `GenerationSettings` → tracer config mapping (mirroring how `color_count` already overrides `TraceConfig.colors` in `tracer.py:_resolve_config`).
2. **Palette-target prompt injection** (G3). When a target palette is supplied, `build_prompts` must list the exact hex values and the tolerance contract ("snap near-matches; do not invent additional hues"), the same way Recraft documents `controls.colors` and Adobe documents Specify Colors. Keep the enforcement in `palette.py` — the prompt only reduces divergence the deterministic pass must later correct.
3. **Gradient switch** (parity with Ideogram `use_gradient`). Add `allow_gradients: bool = True` to `GenerationSettings`; when false, instruct the model to use flat fills only and have `palette.py` collapse any gradients it finds (it already counts `collapsed_gradients`).
4. **Style-reference slots** (G13). Add `style_reference_urls: list[str]` (cap 5–10, matching Recraft/Ideogram caps) and a `style_match: flexible|precise` enum; pass through provider `extra` for OpenAI-compatible endpoints and into the user prompt for VLM providers.
5. **Seed surfacing** (parity with Ideogram `seed` / Recraft `random_seed`). `Capabilities.seed` exists; wire `seed: int | None` into `GenerationSettings` (field already exists) and into provider payloads; record it in provenance so certificate/replay can quote it.

### 5.2 Post-processing engine — `tracer.py`, `optimization.py`, `palette.py`, `fidelity.py`, `validation.py`

6. **Expose the seam/gap fix** (G1). Promote `seam_stroke_px` from `TraceConfig` to a documented setting (`gap_fill: bool`, `gap_fill_width: float 0–5.0`, defaults = current behavior), and add a deterministic white-seam detector (sample along shape boundaries at sub-pixel offsets) so the certificate can report seams found/fixed — Vectorizer.AI's Gap Filler parameter set is the exact template (enabled/clip/non-scaling/stroke_width).
7. **Implement `shape_stacking`** (G2). Add `shape_stacking: "cutouts" | "stacked"` (Vectorizer.AI naming) or `hierarchical|cut_out` (Recraft naming — pick one, document the other as alias). Cut-outs mode: after tracing, subtract each shape from those below (boolean difference) or emit via clip-paths; stacked mode: keep whole underlying shapes. Certificate: overlap_ratio, "regions_are_unique" boolean.
8. **Target-palette enforcement with tolerance and remap** (G3). Extend `enforce_palette` with `target: list[str]`, `tolerance: float` (use existing `delta_e` for distance, document the unit), `remap: dict[str,str]`. Report `PaletteReport.mean_delta_e` already exists — add `target_delta_e_mean`/`target_delta_e_max`. Vectorizer.AI's `processing.palette` grammar (`#RRGGBB -> #RRGGBB ~ 0.1`) is a good JSON-schema analogue.
9. **Grayscale / threshold modes** (G6). New post-pass in `palette.py` or a small `modes.py`: `output_mode: "color" | "grayscale" | "black_white"` + `threshold: int 0–255`. Grayscale = force palette onto the gray ramp; B&W = threshold on luminance then enforce 2 colors. Figma's three Recolor modes are the UX spec.
10. **Curve policy + line-fit tolerance** (G5). Add `curve_policy: {quadratic: bool, cubic: bool, circular_arc: bool, elliptical_arc: bool}` + `line_fit_tolerance: float 0.001–1.0` to tracer output options. Implementation: in `_douglas_peucker_open`/curve-fitting stage, disallowed types degrade to line segments within tolerance (Vectorizer.AI documents exactly this fallback behavior); optionally detect true circular arcs (fit + residual test) for the arc flags. Named presets (Coarse 0.30 / Medium 0.1 / Fine 0.03 / Super Fine 0.01) map to UI dropdown values.
11. **Parameterized-shape fitting** (G8). New pass after tracing: for each closed subpath, test circle/ellipse (algebraic fit + normalized residual), rectangle (min-area-rect + corner-angle test), star/triangle (vertex clustering); replace when residual < threshold. Emit `<circle>/<ellipse>/<rect>`; certificate counts `parameterized_shapes`. Vectorizer.AI keeps these by default (`flatten=false`), Adobe calls them live shapes — the market treats native primitives as a quality signal.
12. **Draw-style stroke output** (G7). `draw_style: "fill_shapes" | "stroke_shapes" | "stroke_edges"` port; stroke width from feature-width estimate (Adobe's "maximum width of features that can be stroked" semantics).
13. **Regroup pass** (G9). Deterministic `group_by: "none" | "color" | "parent" | "layer"` over the traced tree (reuse `semantic.py` traversal); certificate gains `groups` count/depth.
14. **Optimization upgrades** (G15 snap, G22 merge + viewBox). In `optimization.py`: (i) snap near-axis segments to exact 0°/90° within an angular epsilon (Adobe `Snap Curves To Lines`); (ii) merge adjacent same-fill paths when the pixel diff after merging is below threshold (SVGO `mergePaths` parity); (iii) enforce `viewBox` presence and width/height ratio (MDN: viewBox defines user coordinate system — our prompt already asks for it but nothing verifies it). Keep the existing security-boundary rejection behavior for all new passes.
15. **Fidelity metrics** (G19, G20). `fidelity.py`: add second SSIM scale + Sobel edge-density delta; `artifact.py`: add `delta_e_2000` alongside CIE76 (keep old field for test stability: `test_delta_e_is_zero_for_identity_and_symmetric` must keep passing).

### 5.3 UI control — `frontend/src/components/LeftSidebar.tsx`, `RightSidebar.tsx`, `ComparePane.tsx`, `SettingsDialog.tsx`

16. **New "Trace controls" section** (G1, G2, G4, G5, G6, G15): sliders/segmented controls for shape density (1–16), color variety (1–8), shape stacking (Cut-outs/Stacked), curve policy dropdown with tolerance presets, output mode (Color/Grayscale/B&W + threshold), gap-fill toggle + width, corner emphasis, snap-to-axis toggle. Follow the existing `Field`/`Toggle`/`Select` patterns in `LeftSidebar.tsx` (see the existing Colour count / Optimise preset controls) and pass through `GenerationSettings`.
17. **Target palette picker** (G3): hex swatch grid (existing `Reference colours` grid is the pattern — `LeftSidebar.tsx` already has a 5-column colour-count preset grid) + tolerance slider + optional A→B remap rows. Surface `target_delta_e_*` in `CertificatePanel` (`RightSidebar.tsx`).
18. **Preview tier button** (G12): "Preview (fast, reduced)" next to Generate, labeled with estimated token/byte budget; badge on certificate when `preview`.
19. **Export dialog additions** (G10): SVG version select, fixed-size toggle, units + DPI fields, "Illustrator-compatible subset" checkbox, and (phase 2) format select SVG/EPS/DXF/PNG wired to `build_export`.
20. **Certificate panel extensions** (all (d) gaps): show curve types present, parameterized-shape count, overlap/seam metrics, group stats, target-palette ΔE, output mode, gap-fill status — keeping the existing "measured, not claimed" language used in `ComparePane.tsx` ("Descriptive diagnostics only — these metrics do not establish semantic fidelity").

### 5.4 Certificate / QA — `artifact.py`, `assurance.py`, `accessibility.py`, tests

21. **New certificate fields** (measure, never assert): `geometry.parameterized_shapes`, `geometry.groups` {count, max_depth}, `geometry.overlap_ratio`, `geometry.seams_found`, `geometry.snapped_segments`, `curves` {allowed, present, max_line_deviation}, `palette.target_delta_e_mean/max`, `output` {mode, stacking, gap_fill, draw_style}, `accessibility` {aria_labelledby, focusable_false, group_titles}. Populate in `measure()` so both `assure()` and `build_export()` get them for free.
22. **Assurance order stays as-is** (optimize → palette → accessibility → provenance → measure) — the new passes slot into step 1 (geometry) and step 2 (palette) without changing the documented ordering rationale in `assurance.py`.
23. **Accessibility hardening** (G18): `ensure_accessibility` gains `aria-labelledby` wiring (set `id` on `<title>`, reference it from root) and `focusable="false"`; optional per-group titles from `semantic.py`. Update `test_accessibility_adds_only_missing_semantics` accordingly (it must still verify "existing content is never overwritten").
24. **Dry-run endpoint** (G11): `POST /api/v1/generations/dry-run` returning sanitizer verdict, palette feasibility (requested vs reachable colors — we already detect `fewer-distinct-colors-than-requested`), estimated nodes/bytes from preprocessing dimensions, and warnings. Test in `test_api.py`.
25. **Test coverage per gap** (matches existing test style in `backend/tests/`): each new deterministic pass gets (i) unit test on a fixture SVG, (ii) security-boundary rejection test (mirroring "Optimization rejected by security boundary; original kept"), (iii) certificate-field presence test in `test_artifact.py`, (iv) end-to-end through `assure()` in `test_assurance.py`.
26. **Do not regress existing guarantees:** palette exactness (`test_certificate_palette_count_matches_measurement_with_transparent_stop`), optimizer security gate, lean export profiles stripping metadata (`exporting.py` LEAN_PROFILES), and the descriptive-only framing of fidelity metrics.

---

## 6. Claims not verified

Everything below was deliberately left unknown rather than inferred. Anything not listed here and marked [High] was read verbatim from the cited Tier-1/Tier-3 page on 2026-12-04.

1. **Ideogram vector-endpoint pricing** — not in the models.md price table; live pricing page is JS-rendered. Mechanism to obtain it (`dry_run` → `PriceQuote`) is verified; the number is not. **[Unknown]**
2. **Ideogram `mode` / `shape_density` / `color_variety` / `use_gradient` / `aspect_ratio` default values and aspect-ratio enum values** — parameter existence and ranges are verified; defaults are not stated on the page (except where noted). **[Unknown]**
3. **Adobe Image Trace slider numeric ranges** for Paths/Corners (0–100 etc.) — the help page describes behavior and gives Noise guidance values (20–50 / 1–10) but no numeric bounds for Paths/Corners. **[Unknown from this source]**
4. **Adobe "trace result shifts slightly down and right and cannot be corrected"** — quoted verbatim from Adobe's own presets page; we did not reproduce it. **[Medium — vendor claim]**
5. **Figma Vectorize internals** — no public API; algorithm, shape limits, curve policy, whether output SVG can be exported with parameters: all **[Unknown/not applicable]**. Blog claims about workflow outcomes are Tier-2 **[Medium]**.
6. **Recraft `v1_pro` ("Vectorizer Pro") quality claims** — "cleaner SVGs with smooth curves, straight lines and sharp corners" is Recraft's wording; no published metrics or parameters beyond `version`. **[Medium — vendor claim]**
7. **Vectorizer.AI Vector Graph / corner control / symmetry / repeat / geometry-model internals** — feature existence verified from their own docs/app flags; algorithms, thresholds, and parameter ranges for the *web-only* controls are not published (the API parameter table above is complete for the API; web-only controls have no public parameter set). **[Unknown]**
8. **Competitor fidelity numbers** (any "X% more accurate" style claims) — none were used; no competitor publishes benchmark methodology we could verify.
9. **Wayback capture drift (Adobe)** — Image Trace panel options read from a 2025-11-26 capture; presets page and Text-to-Vector page report their own "Last updated" dates (Oct 25, 2026 / Dec 16, 2025) inside captures fetched on the access date. Adobe may have changed pages between capture and access date. **[Tier-3 caveat]**
10. **Market-wide completeness** — because `websearch` was unavailable (HTTP 402), this report cannot rule out a 2026 entrant outside the requested five (e.g. a new native-SVG model or a design-tool vectorizer) that we did not reach by direct URL. The five requested competitors were all reached successfully.
11. **`session`-local facts** — pricing pages change; all prices were read on 2026-12-04 and should be re-checked before being quoted externally.

---

## Appendix — source index (all fetched 2026-12-04)

**Vectorizer.AI (Tier 1)**
- https://docs.vectorizer.ai/api/documentation — endpoints, full parameter table, modes, credits
- https://docs.vectorizer.ai/api/outputOptions — curve presets, gap filler, grouping, shape stacking details
- https://vectorizer.ai/pricing — web/API pricing (Tier 2)

**Ideogram (Tier 1)**
- https://developer.ideogram.ai/v2/api-reference/vectors/image-to-svg.md — vectorize parameters
- https://developer.ideogram.ai/v2/api-reference/vectors/generate-svg.md — generate parameters
- https://developer.ideogram.ai/v2/api-reference/vectors/llms.txt — endpoint table, `object_type: svg.generation`
- https://developer.ideogram.ai/ideogram-api/models.md — vector model table, quality enum, price table (no vector price)
- https://developer.ideogram.ai/llms.txt — docs index / agent instructions

**Recraft (Tier 1)**
- https://www.recraft.ai/docs/api-reference/tools/vectorize.md — vectorize parameters, input limits
- https://www.recraft.ai/docs/api-reference/models/recraft-v4-1.md — vector variants, generation controls
- https://www.recraft.ai/docs/api-reference/pricing.md — unit prices (Tier 2)

**Adobe (Tier 1 content via Tier 3 Wayback)**
- https://helpx.adobe.com/illustrator/desktop/manage-objects/traces-mockups-symbols/image-trace-panel-options.html — capture: https://web.archive.org/web/20251126022927/…
- https://helpx.adobe.com/illustrator/desktop/manage-objects/traces-mockups-symbols/image-trace-presets.html — via Wayback (page states last updated Oct 25, 2026)
- https://helpx.adobe.com/illustrator/using/text-to-vector-graphic.html — via Wayback (serves "Generate scenes, subjects, and icons", last updated Dec 16, 2025)

**Figma (Tier 1/2)**
- https://help.figma.com/hc/en-us/articles/38031452710807-Generate-and-edit-vectors-with-Figma-AI — Vectorize workflow + Recolor modes + availability
- https://www.figma.com/blog/introducing-vectorize/ — Feb 4, 2026 launch post (Tier 2)

**Standards & SOTA references (Tier 1)**
- https://svgo.dev/docs/preset-default/ — SVGO default plugin list (optimization parity reference)
- https://en.wikipedia.org/wiki/Ramer–Douglas–Peucker_algorithm — curve simplification reference (implemented in `tracer.py`)
- https://en.wikipedia.org/wiki/Color_difference — CIE76/CMC/CIE94/CIEDE2000 family (ΔE2000 gap)
- https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html — WCAG 2.2 SC 1.1.1 (accessibility gap)
- https://www.w3.org/WAI/tutorials/images/ — text alternatives guidance (title/desc/long-description patterns)
- https://developer.mozilla.org/en-US/docs/Web/SVG/Attribute/viewBox — viewBox semantics (normalization gap)
