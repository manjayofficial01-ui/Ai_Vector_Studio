# API reference

Base path: `/api/v1`. All bodies are JSON unless noted. Errors use:

```json
{ "error": { "code": "validation_error", "message": "...", "details": {} } }
```

All `/api/v1` routes require `Authorization: Bearer <token>` when `API_TOKEN` is configured. The packaged desktop app generates a per-launch token and passes it through the isolated preload bridge; SSE uses `?token=` because `EventSource` cannot set headers. Tokenless calls are accepted only from loopback. JSON bodies larger than `MAX_JSON_BODY_BYTES` (default 2 MiB) return 413, and concurrent generations are capped by `MAX_CONCURRENT_GENERATIONS` with a 429 + `Retry-After`.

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
| POST | `/api/v1/generations` | Start job; body `{project_id, image_id, provider_id, settings}` (settings below) |
| GET | `/api/v1/generations/:id` | Current state, raw output, validated SVG, `certificate`, `settings` |
| GET | `/api/v1/generations` | List, optionally `?project_id=`; each row includes the parsed certificate |
| GET | `/api/v1/generations/:id/events` | SSE stream; supports `?lastEventId=` and `Last-Event-ID` |
| GET | `/api/v1/generations/:id/replay` | Recorded deltas and checkpoints |
| POST | `/api/v1/generations/:id/cancel` | Request cancellation |
| POST | `/api/v1/generations/:id/resume` | Seed a new job from last valid SVG/raw output |
| PATCH | `/api/v1/generations/:id/svg` | Sanitise and save a manual edit as a new revision; body `{svg, label}` |
| GET | `/api/v1/generations/:id/revisions` | List immutable revisions |
| POST | `/api/v1/generations/:id/revisions/:revision/restore` | Restore a revision by creating a new one |

SSE event frames look like:

```
id: 17
event: generation.delta
data: {"jobId":"gen_…","seq":17,"type":"generation.delta","ts":"…","data":{"delta":"<svg …","offset":42,"take":1}}
```

### Artifact contract settings

`settings` accepts the existing generation controls plus these opt-in fields:

| Field | Type | Default | Meaning |
|---|---|---|---|
| `color_mode` | `unlimited` \| `max` \| `exact` | `unlimited` | Deterministic post-generation palette enforcement; `max` never exceeds N, `exact` reports when N is unreachable |
| `color_count` | int 2–256 | `null` | Target number of distinct **opaque** colours; translucent paints are preserved as alpha tints unless `count_transparency` is set |
| `count_transparency` | bool | `false` | Key the palette on RGBA, so distinct alpha values consume slots |
| `optimize_preset` | `none` \| `preserve` \| `balanced` \| `minimize` | `none` | Run the existing optimiser inside the generation path before palette enforcement |
| `accessible` | bool | `true` | Guarantee `role="img"`, `<title>` and `<desc>` on the published SVG |

The assurance order is optimise → palette → accessibility → provenance → measure. The `generation.metrics` SSE event carries `data.certificate` (schema `vector-studio/artifact/1`), and the completed generation row stores the same object. The certificate reports measured colours, geometry, effects, true-vector status, optional optimisation/palette/fidelity reports and warnings. `fidelity` is descriptive (frequency-weighted palette ΔE to the reference), not a semantic accuracy score.

Event types: `job.started`, `job.queued`, `image.preprocessed`, `model.connected`, `generation.delta`, `generation.metrics`, `generation.checkpoint`, `preview.updated`, `continuation.started`, `validation.started`, `validation.warning`, `repair.started`, `generation.completed`, `generation.cancelled`, `generation.failed`. Heartbeats are emitted as comments after 15 s of silence.

## Parametric head

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/head/default` | Canonical `HeadRigV1` JSON; the server owns the landmark constants |
| POST | `/api/v1/head/render` | `{rig, settings?}` → `{svg, digest, geometry, certificate, warnings}` |

`rig` must conform to `HeadRigV1` (`schemaVersion`, camera, pose, Loomis scaffold, proportions, demographic morphs, FACS AUs, landmarks and spline chains). Euler angles are authoritative; the redundant quaternion from the source specification is intentionally absent. Demographic fields are explicit stylisation inputs and are never inferred from an image. The optional φ overlay is accepted for compatibility but does not alter base geometry.

Rendering is pure and side-effect free: no provider, generation row, image or database write is involved. The emitted SVG is handed to the same assurance pipeline as model output, so the response certificate is measured on the published bytes. Provenance uses the rig digest as `generationId` and `mode="parametric-head"`. Credentials never enter this path. Schema violations (including an unknown chain id or an unsafe rig id) return HTTP 422 with FastAPI's standard `detail` array; a camera inside the rig or another unrenderable geometry returns a structured 422 `validation_error`.

## SVG tools

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/svg/validate` | `{svg, repair}` → validity, issues, stats |
| POST | `/api/v1/svg/repair` | Alias for validate with repair enabled |
| POST | `/api/v1/svg/optimize` | `{svg, preset}` → optimized SVG, byte counts, changes |
| POST | `/api/v1/svg/layers` | `{svg}` → semantic tree and stats |
| POST | `/api/v1/svg/compare` | Two data URLs → SSIM, edge, color, pixel metrics |
| POST | `/api/v1/svg/scene?image_id=` | Deterministic scene plan |
| POST | `/api/v1/export` | `{svg, format, project, generation_id?}` → content, mime, filename |

Export formats: `svg`, `svg-browser`, `svg-editor`, `svg-compact`, `raw`, `project`.

When `generation_id` is supplied, the server reads that generation and its provider record, then embeds a provenance block (`<metadata id="vs-provenance">`) with generation id, provider id/type, model id, mode and a settings digest — never credentials. Full SVG profiles also embed a freshly measured certificate (`<metadata id="vs-certificate">`). The lean profiles `svg-browser` and `svg-compact` strip inherited metadata and do not attach either block; they keep accessible `role`, `<title>` and `<desc>` semantics. `project` export includes a `provenance` object. Palette counts describe opaque colours by default, so a translucent tint may remain in the document without consuming a target slot.

## Multi-worker note

The event broker is in-process. A multi-worker deployment must replace `app/core/jobs.py` with a Redis stream emitting the same `Event` wire format; the SSE endpoint contract does not change.

Interactive OpenAPI docs are served at `/docs` when running uvicorn directly.
