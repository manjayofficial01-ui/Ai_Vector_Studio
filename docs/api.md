# API reference

Base path: `/api/v1`. All bodies are JSON unless noted. Errors use:

```json
{ "error": { "code": "validation_error", "message": "...", "details": {} } }
```

## Public

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Service health |
| GET | `/api/v1/config/public` | Non-secret runtime limits |
| GET | `/api/v1/provider-types` | Registered adapter types |

## Providers

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/providers` | List providers with masked credentials |
| POST | `/api/v1/providers` | Create provider; capabilities default from adapter |
| PATCH | `/api/v1/providers/:id` | Update provider; omit `api_key` to keep existing |
| DELETE | `/api/v1/providers/:id` | Delete provider |
| POST | `/api/v1/providers/test` | Test connectivity and discover capabilities |
| GET | `/api/v1/models` | Model view over configured providers |

`POST /providers` accepts `name`, `type` (`mock`, `openai-compatible`, `native-svg`, `custom-rest`), `base_url`, `model_id`, `api_key`, `timeout_seconds`, `system_prompt`, `preprocessing_profile` and optional `capabilities`.

## Projects and images

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/projects` | Create project (`title`) |
| GET | `/api/v1/projects` | List projects |
| GET | `/api/v1/projects/:id` | Project with images and generations |
| PATCH | `/api/v1/projects/:id` | Rename |
| DELETE | `/api/v1/projects/:id` | Delete (cascades) |
| POST | `/api/v1/images` | multipart form: `project_id`, `file` |
| GET | `/api/v1/images/:id` | Image metadata |
| GET | `/api/v1/images/:id/file` | Original bytes |
| POST | `/api/v1/images/:id/preprocess?profile=reference` | Preprocess and return metadata + preview |

## Generation

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/generations` | Start job; body `{project_id, image_id, provider_id, settings}` |
| GET | `/api/v1/generations/:id` | Current state, raw output, validated SVG |
| GET | `/api/v1/generations` | List, optionally `?project_id=` |
| GET | `/api/v1/generations/:id/events` | SSE stream; supports `?lastEventId=` and `Last-Event-ID` |
| GET | `/api/v1/generations/:id/replay` | Recorded deltas and checkpoints |
| POST | `/api/v1/generations/:id/cancel` | Request cancellation |
| POST | `/api/v1/generations/:id/resume` | Seed a new job from last valid SVG/raw output |

SSE event frames look like:

```
id: 17
event: generation.delta
data: {"jobId":"gen_…","seq":17,"type":"generation.delta","ts":"…","data":{"delta":"<svg …","offset":42,"take":1}}
```

Event types: `job.started`, `job.queued`, `image.preprocessed`, `model.connected`, `generation.delta`, `generation.metrics`, `generation.checkpoint`, `preview.updated`, `continuation.started`, `validation.started`, `validation.warning`, `repair.started`, `generation.completed`, `generation.cancelled`, `generation.failed`. Heartbeats are emitted as comments after 15 s of silence.

## SVG tools

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/svg/validate` | `{svg, repair}` → validity, issues, stats |
| POST | `/api/v1/svg/repair` | Alias for validate with repair enabled |
| POST | `/api/v1/svg/optimize` | `{svg, preset}` → optimized SVG, byte counts, changes |
| POST | `/api/v1/svg/layers` | `{svg}` → semantic tree and stats |
| POST | `/api/v1/svg/compare` | Two data URLs → SSIM, edge, color, pixel metrics |
| POST | `/api/v1/svg/scene?image_id=` | Deterministic scene plan |
| POST | `/api/v1/export` | `{svg, format, project}` → content, mime, filename |

Export formats: `svg`, `svg-browser`, `svg-editor`, `svg-compact`, `raw`, `project`.

## Multi-worker note

The event broker is in-process. A multi-worker deployment must replace `app/core/jobs.py` with a Redis stream emitting the same `Event` wire format; the SSE endpoint contract does not change.

Interactive OpenAPI docs are served at `/docs` when running uvicorn directly.
