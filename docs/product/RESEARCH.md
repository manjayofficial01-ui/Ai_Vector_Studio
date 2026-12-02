# RESEARCH — Vector Studio

## Reference evidence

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

## Differentiation decisions
- Keep the reference profile as one selectable preprocessing mode, not the only path.
- Add a provider abstraction so OpenAI-compatible endpoints, local vLLM, and custom REST adapters are interchangeable.
- Add streaming-safe rendering, semantic layers, repair, replay, and comparison — application-level features independent of the model.

## Deliberately not built
- Model training, fine-tuning, or weight download.
- Multi-user authentication/RBAC (documented upgrade path only).
- Native mobile apps.
