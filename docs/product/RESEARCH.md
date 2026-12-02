# RESEARCH — Vector Studio

Two research cycles are recorded here. Cycle 1 establishes the technical reference for model-driven reconstruction. Cycle 2 (2026-12-02) assesses a 27-page competitive-research document for the vector-art category against live sources and against this codebase, and converts it into product decisions.

---

## Cycle 1 — Reference evidence

**Source:** `https://raw.githubusercontent.com/baidu/Unlimited-SVG/main/README.md` — **observed** 2026-12-02 via WebFetch. Quoted facts:

- "2048 × 2048 global inference" and "ImageOps.pad ... long edge to 2048 pixels ... center the image on a gray 2048 × 2048 canvas without tiling."
- "Transparent pixels are composited onto white first, so images with alpha do not turn black."
- Code: `ImageOps.pad(flatten_alpha(ImageOps.exif_transpose(image)), (2048,2048), method=Image.Resampling.BICUBIC, color=(127,127,127))`.
- Prompt: `model.infer(..., prompt="<image> SVG:", image_file=..., base_size=2048, image_size=2048, crop_mode=False, eval_mode=True)`.
- vLLM example: OpenAI-compatible `chat.completions.create`, `temperature=0, top_p=1, max_tokens=30000, stream=True`, `max-model-len 32768`, `--limit-mm-per-prompt '{"image":1}'`.
- Temperature guidance: low 0–0.3 for CAD/diagrams/charts; 0.5–0.8 for natural scenes.
- Output handling: regex-extract `<svg ... </svg>`, `ElementTree.fromstring`, write file.

**Derived:** the reference-compatible adapter should use `<image> SVG:`, no tiling, gray 127 padding, and greedy decoding. General-purpose VLMs need a richer system prompt (embedded in the build spec).

**Inferred / not verified:** exact tokenizer behavior, model weights, and qualitative output quality. No model was downloaded or run. No claim is made about inference speed.

---

## Cycle 2 — The vector-art competitive landscape

### What was reviewed, and how

The document under review is `docs/research/vector-art-competitive-research.pdf` (research edition, 2 December 2026, adapted from earlier chat research). It profiles five competitors — Adobe Illustrator, CorelDRAW, Vectorizer.AI, Inkscape and Vector Magic — across two comparison matrices, a 231-item feature inventory in ten categories, a control-panel specification, fourteen differentiation opportunities, a five-phase roadmap and a proposed benchmarking framework. Its declared core requirement is *the number of reference colours to use*.

Thirty-one of its competitor claims were re-checked against live sources, overwhelmingly tier 1 vendor documentation: 26 confirmed, 4 partly confirmed, 1 contradicted. Every claim, its source URL, access date and source tier are recorded in `docs/research/evidence/verify-adobe-corel.md` and `docs/research/evidence/verify-vai-inkscape-vectormagic.md`. The inventory was mapped item by item against this codebase — 231 rows, each with a code pointer — in `docs/research/evidence/inventory-gap.csv`, with the narrative in `docs/research/evidence/inventory-gap-summary.md`. Market omissions were swept separately in `docs/research/evidence/market-landscape-gaps.md`. The document itself states that its links were not rechecked and that no hands-on benchmark was run; this cycle is the recheck.

### What survives verification

The Adobe half of the document is solid. Every Image Trace claim checks out against Adobe's current panel documentation, including the two details most likely to be wrong in a competitive analysis: gradient detection is real but conditional (linear gradients only, and only under the enhanced photo presets or the Color/Grayscale modes with the Automatic or Full Tone palette), and the trace statistics are exactly paths, anchors and colours. The generative feature inventory is complete and current — Concept to Vector, Text to Vector Graphic, Text to Pattern, Generative Shape Fill, Generative Recolor, Generative Expand and Prompt to Edit all exist as described. The document's sharpest observation also survives: Adobe's "12 preferred colours" is a *colour-preference* cap shared by the generative features, sitting beside a separate "No. of colors" control, while Image Trace's own ceiling is 2–256 through the scripting API, so the framing "12 preferred versus a much larger trace capacity" is accurate.

Vectorizer.AI is the most technically accurate section of the document. Six of its eight claims check out verbatim against the vendor's API documentation, including the two most technical — the `processing.max_colors` semantics (2–256, 0 meaning unlimited, 1 collapsing to 2) and the 1 024-colour palette ceiling with tolerance and transparent-removal syntax. One caveat the document understates is worth surfacing: gap-filler strokes are painted in the *average* of the two adjacent shape colours, so `max_colors` is a target rather than a hard guarantee on the delivered palette. That is a practical trap for any pipeline that asserts an exact colour count, and it is the exact trap this product would fall into if it copied the same approach without checking.

### Where the document is wrong

The CorelDRAW half carries the most significant errors, and they cluster in how PowerTRACE is characterised. The document claims PowerTRACE "preserves the underlying object hierarchy of production shapes"; this is **contradicted** by both Corel's documentation and Corel's own product copy. Traced results are flat, auto-grouped colour regions, areas hidden by overlapping objects are discarded by default, and the September 2026 update explicitly *changed* the resulting object structure and reorganised trace components in the Objects inspector. The document is probably trying to make the weaker but true point that traced output remains editable grouped production shapes, and should say that instead. The document also describes "Quick Trace, Outline Trace and Centerline Trace" as three peer modes; Corel ships two methods — Centerline for strokes and Outline for fills — plus Quick Trace, a one-step shortcut that replays the last-used settings. That distinction is not pedantic: the numeric "Number of colors" field, colour merging and colour deletion exist under Outline Trace only, so a comparison presenting Corel's colour control as universal is inaccurate. Third, "automatic downsampling" is the long-standing PowerTRACE Performance slider, not an AI capability, and listing it beside genuine AI features overstates Corel's AI coverage. Two smaller corrections round out the Adobe side: the "up to eight variations" figure belongs to Concept to Vector in Illustrator 31.0, not to generative AI in general (Generative Expand still returns three), and Icon Sheets is English-only and beta-only, which materially limits its competitive relevance today.

Two Vectorizer.AI claims need rewording rather than retraction. "Vector Graph" is presented by the vendor as a proprietary internal computational-geometry framework that keeps neighbouring shapes aligned — there is no `output.vector_graph` parameter anywhere in the API, so it belongs in an engine-capabilities row, not an output-options row. The "processed reference reuse token" is officially the **Image Token**, delivered via the `X-Image-Token` response header when `policy.retention_days > 0`; it is what lets a caller pull SVG, PDF, EPS, DXF and PNG renders of the same processed result without re-vectorizing. The document's claim that only one of the five tools has a programmatic vectorization API survives only if "API" is read narrowly as a *hosted* API: Inkscape 1.4 shipped an `object_trace` action whose argument format is `{number of scans},{smooth},{stack},{remove_background},{speckles},{smooth_corners},{optimize}`, usable in batch via `--actions-file`.

Two substantive capability facts should be added rather than merely corrected. Vectorizer.AI does **not** do centreline tracing, and says so bluntly — stroked geometry becomes narrow filled shapes — which is a real gap against Inkscape for line art and CAD-style drawings. And Vectorizer.AI flattens gradients into colour bands exactly as Vector Magic does: its output option set contains no gradient control and each shape carries a single fill colour. The document presents gradient fidelity as a point in Vectorizer.AI's favour; that comparison must be dropped. Notably, Adobe is the only tool in the set that emits editable vector gradients, and the document's own matrix already says so — the error is only in the Vectorizer.AI profile.

### What the document does not see

The review profiles five incumbents that already had tracing, which prices a 2024 market. The 2026 market has moved in three directions the document does not acknowledge.

First, cloud image-to-vector has commoditised. Recraft's `POST /v1/images/vectorize` costs about $0.01 per image and is the closest public analogue to this product — a model-agnostic API with a local vLLM path, a `controls.colors` parameter and shape-stacking control. Ideogram shipped a Vector product in October 2026 offering text-to-SVG and image-to-SVG with native gradients, which invalidates the matrix's "text-to-vector: —" rows for every non-Adobe tool. Figma shipped a native Vectorize tool in February 2026 with a recolour slider, meaning a first-class colour-count control now arrives from the default SVG destination in the tool most designers already live in.

Second, the professional editor is no longer necessarily paid. Affinity by Canva is free and ships an Image Trace tool, which removes the paid-versus-free professional split the matrix assumes. Photopea offers a free, no-upload tracer with a "Number of colors" control — the very control the document rates "very high value, medium difficulty" — and Vector Magic's DXF export is Windows-desktop-only while its AI features are Mac-only.

Third, the semantic reconstruction the document places in Phase 3 and Phase 4 is now partly a model download. OmniSVG 1.1 ships open weights at 4B and 8B parameters, and VTracer gives an open, reproducible node-and-fidelity benchmark — a benchmark the document's own evaluation section lacks. For a local-first product this matters more than it does for a cloud product: the offline path the document treats as a Phase 3 differentiator already has published numbers behind it.

One omission is an opportunity rather than a threat. The sweep found no tool that emits accessible SVG semantics — `title`, `desc` and `role` — even though the W3C SVG Accessibility API Mappings have been a working draft since October 2026. Every tool examined produces decorative markup that a screen reader cannot describe. This is a cheap, uncontested position for a product that already owns a server-side SVG boundary.

The document's pricing reality is also stale: it compares $9–10 monthly subscriptions where the 2026 comparison is per-image pricing of $0.01–0.10 against free open weights and free browser tools.

### The inventory against this codebase

The document's arithmetic is sound: the ten category counts sum to 231, which confirms its own correction from an earlier total of 221. The classification distribution, computed from the transcribed inventory, is 22 Essential, 86 Standard, 86 Advanced, 29 Cutting-edge and 8 Professional. Two consequences deserve attention. First, only 22 of 231 items are called Essential, so the "Essential" label cannot be read as "what every product needs" — it is one of five equally weighted planning judgments, and the document says so. Second, the 115 Advanced and Cutting-edge items together are 49.8% of the inventory and are explicitly labelled "not independently measured industry adoption". A document that is half proposed innovation cannot also be used as a market requirements list without separating the two.

Mapping all 231 items against the codebase gives 29 implemented, 75 partial, 127 absent and **no unknowns** — every absence was confirmed by reading the module that would own the behaviour rather than by grep alone. The distribution is not uniform, and the naive reading is wrong in both directions. Categories B (preprocessing, 0 of 18) and F (manual editing, 1 of 33) look catastrophic and are not: the PDF's preprocessing taxonomy describes adjustment sliders — brightness, contrast, saturation, sharpening — and its editing taxonomy describes a drawing application with a pen, Bézier handles and boolean path operations. Vector Studio deliberately has neither, because it is a reconstruction studio whose editing surface is the model's output plus XML, not an authoring tool. Category D (vectorization engine, 1 implemented of 34) is the same story with a sharper edge: the inventory's items describe a classical tracer, and this product has no tracer, so "partial" there consistently means "delegated to the model prompt, permitted but never verified in code".

Where the gaps are real is the colour family and the certification family. COL-01, the document's declared core requirement and the one thing all five competitors expose, is implemented only as a boolean `color_simplification` string interpolated into the prompt (`backend/app/engines/prompting.py:142`). There is no numeric control, no palette, and nothing anywhere that counts the colours of an output (QA-14, absent). The eight implemented preview and quality-assurance items are concentrated in comparison and inspection, which is where this product already invests.

### The mismatch that decides what to build

The document's Phase 01 "reliable vectorization MVP" describes import, preprocessing, colour quantisation, segmentation, Bézier fitting, path simplification, live comparison and genuine SVG export — that is a classical raster tracer. This product's architecture is model-in-the-loop: a normalized reference goes to a provider, streamed SVG text comes back, and the server sanitises and publishes it. These are different products that happen to share an output format. Building the document's Phase 01 as specified would mean writing a Bézier-fitting engine that competes with Potrace while abandoning the provider abstraction that is this product's actual differentiator.

The inventory is therefore a **requirements catalogue, not an architecture**, and it should be mined for requirements only. The one place where the document's core requirement translates natively into this architecture is colour count — and there it maps onto something the product does not have at all. A deterministic pass over the generated SVG can quantise fills and gradient stops to a target palette and then report the *actual* number of distinct colours in the published artifact. That is a post-condition on the artifact, which is exactly the kind of invariant the engine should own, and it costs a fraction of a tracing engine because the geometry already exists.

The five competitors expose colour count as a **request** to their engine, and none of them reports what came back. Vector Studio can expose it as a **guarantee**: requested N, actual M, divergence stated, plus node economy, true-vector status and accessible semantics on the same certificate. That is the defensible position, and it is the one the document's own words point to when it insists that the actual palette be validated after optimization and export rather than only the requested value.

### Differentiation decisions (cycle 2)

- Adopt the document's requirement inventory as a checklist for the artifact contract, not as a build plan. Every addition must be expressible as a property of the published SVG.
- Make colour count a deterministic post-generation constraint on the artifact, with the actual count reported next to the requested count. Never rely on the model to honour a count.
- Extend the artifact contract beyond colour: node and path economy, true-vector status, gradient and transparency usage, and reference fidelity, all measured and all attached to the generation.
- Emit accessible SVG semantics — `title`, `desc`, `role` — by default. No competitor in the reviewed set does this, and the server-side boundary already exists to enforce it.
- Keep the provider port as the differentiator the document undervalues. It prices Adobe and Corel as the incumbents to beat, but the defensible position for a small product is the opposite: model-agnostic, local-first, and measurably honest about what the artifact contains.
- Preserve the honest-uncertainty stance the product already has. The document is careful about its own limits; the product should be more careful than the market.

### Deliberately not built (updated)

- A classical tracing engine (Bézier fitting, contour tracing, centreline tracing, colour-region segmentation as algorithms). The model does this work; a second engine would duplicate it badly.
- A full manual illustration workspace — pen tool, Bézier handles, boolean path operations, live path effects. That is Illustrator, not this product. XML-level editing plus a layer tree is the deliberate ceiling, and the gap analysis lists it honestly rather than pretending otherwise.
- Raster adjustment sliders (brightness, contrast, saturation, sharpening). The reference profile normalises once, deterministically, and the model sees a 2048² reference.
- Print-production colour management — spot colours, separation preview, bleed, ICC profiles. Eight Professional items in the inventory; none is a differentiator for a reconstruction tool and all carry compliance weight.
- A hosted multi-service or batch platform. The local-first single-user deployment is the product's shape, and the document's Phase 5 ecosystem is a different business.

### Open questions

- ~~Does a deterministic palette pass degrade the model's geometry?~~ **Settled (2026-12-02):** the spike in `docs/product/VALIDATION.md` measured 20 quantisations over five generated artifacts. Node counts, path counts and every `d` attribute were unchanged; the cost is colour shift (mean ΔE 0.1–48.1), now reported in the certificate. Model-level fidelity to the source image with real providers remains unmeasured.
- Will users pay for a guarantee, or do they want a request? The competitive evidence supports the guarantee, but no user has been asked.
- Is the manual-editing ceiling a genuine limitation for the target users, or a correct scoping decision? The gap analysis lists twenty-two absent editing items; without user evidence that is an assumption, not a validated position.
- What is the real cost and latency envelope per artifact across providers? No measurement exists, so no performance claim can be made.
