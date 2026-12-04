# Custom model integration

The frontend imports no provider code. To add a model, configure an adapter or add a small Python class under `backend/app/engines/providers/`. Nothing in the React app changes.

## 1. No-code setup

Open **Settings → New provider**.

### OpenAI-compatible multimodal endpoint

Use this for OpenAI, Azure-compatible gateways, local vLLM, or any server exposing `POST /v1/chat/completions` with image content parts.

- **Type:** `openai-compatible`
- **Base URL:** e.g. `https://api.openai.com/v1` or `http://127.0.0.1:10000/v1`
- **Model identifier:** served model name
- **API key:** optional for local servers (use `EMPTY` if required)
- **Preprocessing:** `reference` for native SVG models, otherwise `square`

The adapter sends a system prompt plus a user message with an `image_url` data URI and the reconstruction instruction. Responses are normalized from SSE `choices[0].delta.content`. Usage is reported as measured when the provider supplies it; otherwise token counts are labelled estimates.

For a local vLLM server, set `ALLOW_LOCAL_PROVIDERS=true`. Example server flags derived from the reference project: `--max-model-len 32768 --limit-mm-per-prompt '{"image":1}' --no-enable-prefix-caching`.

### Optional server-side bootstrap (OpenAI-compatible example: xKiro)

Any OpenAI-compatible gateway can be configured in **Settings → New provider** using the fields above. The bootstrap below is optional: it seeds one or more providers at startup from `backend/.env` (already gitignored) so a credential never has to be pasted into the browser. xKiro is used here as a concrete example.

```dotenv
XKIRO_BASE_URL=https://api.xkiro.com/v1/
XKIRO_API_KEY=sk-...
XKIRO_MODEL_IDS=qwen/qwen3.8-omni-flash:free,qwen/qwen3.8-max:free,sensenova/sensenova-6.8-flash-lite
```

On startup, Vector Studio fetches the live `/v1/models` catalog and seeds one provider per valid chat model. Provider rows store `api_key_env=XKIRO_API_KEY`, not the secret itself; `/api/v1/providers` returns only a masked value. The invalid `sensenova/sensenova-u1.5-lite` ID is deliberately skipped because the live API reports it as an image-generation model, not a chat model.

Observed on 2026-12-02:

| Model | Status |
|---|---|
| `qwen/qwen3.8-omni-flash:free` | Vision chat; verified end to end |
| `qwen/qwen3.8-max:free` | Vision chat; verified end to end |
| `sensenova/sensenova-6.8-flash-lite` | Vision chat; verified end to end, can return transient capacity errors |
| `sensenova/sensenova-u1.5-lite` | Image-generation model; rejected by chat completions |

The shared `openai-compatible` adapter sets `stream_options.include_usage=true`, disables reasoning for the seeded Qwen models (`off`) and SenseNova (`none`), and raises visible errors if the gateway sends a mid-stream error frame. **Test connection** performs a real model probe, so an invalid model or bad key fails before generation starts.

### Native image-to-SVG endpoint

Use this for specialized models that expect the minimal prompt `<image> SVG:` rather than instruction-following text.

- **Type:** `native-svg`
- **Base URL:** server root
- **Generate path:** set `extra.generate_path` to your path (default `/generate`)
- **Health check:** `GET {base_url}/health`

Payload:

```json
{
  "model": "Unlimited-SVG",
  "image": "data:image/png;base64,…",
  "prompt": "<image> SVG:",
  "temperature": 0,
  "max_tokens": 30000,
  "stream": true
}
```

The adapter accepts SSE `data:` frames with `delta`, `text` or plain text chunks. It does not force a system prompt or an instruction format the model does not support.

### Deterministic mock

No URL or key. It emits real vector primitives derived from the image palette in deterministic chunks. Clearly labelled `mock` in the UI and status bar. Use it for development and tests only.

## 2. Capabilities

Capabilities decide which UI controls are enabled. Declare them in the provider form or return them from `capabilities()` in an adapter:

| Field | Effect when false |
|---|---|
| `image_input` | Provider rejected for image jobs |
| `streaming` | No live deltas |
| `context_window` / `max_output_tokens` | Drives the effective output budget |
| `temperature` | Temperature presets disabled |
| `continuation` | Automatic continuation blocked with a visible warning |
| `structured_output` | Scene-plan pass falls back to deterministic analysis |
| `native_svg` | Rich reconstruction prompt is used instead of `<image> SVG:` |
| `seed` | Seed control hidden |

The effective output allowance is computed as:
`min(requested, provider.max_output_tokens, context_window − image_tokens − prompt_tokens)`.
A 30k-token budget is a reference profile, not a universal capability.

## 3. Writing an adapter

Subclass `BaseProvider` in `backend/app/engines/providers/`:

```python
from app.engines.providers.base import BaseProvider, GenerationChunk
from app.models.schemas import Capabilities, ProviderTestResult

class MyProvider(BaseProvider):
    type = "my-adapter"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(streaming=True, continuation=True)

    async def test_connection(self) -> ProviderTestResult: ...

    async def stream(self, request):
        # request.image_path is the preprocessed PNG
        # request.system_prompt / user_prompt come from the prompt engine
        yield GenerationChunk(delta="<svg …")
```

Register it in `REGISTRY` in `providers/registry.py` and add the type to `ProviderCreate.type` in `models/schemas.py`. That is the only backend change required; the SVG editor, renderer, validation and replay are model-agnostic.

## 4. Security rules

- Never send an API key through the browser after saving it. The write request is the only transmission; reads return a masked value. Server-seeded providers can use `api_key_env` so the raw secret stays in `.env` and never enters SQLite.
- Provider URLs are validated for scheme, embedded credentials and private/loopback addresses. Remote hosts must use HTTPS.
- Set `ALLOW_LOCAL_PROVIDERS=true` only on a trusted self-hosted network.
- Model output is untrusted data. It is sanitized before preview and again before final validation/export.
- Do not give a model tool access, credentials or filesystem access. The application never executes model-provided code.
