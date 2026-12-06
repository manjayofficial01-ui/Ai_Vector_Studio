"""Versioned REST + SSE API."""

from __future__ import annotations

import asyncio
import json
import os
import xml.etree.ElementTree as ET
from typing import Any

from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.config import is_hosted, settings
from app.core.errors import NotFoundError, RateLimitError, ValidationError
from app.core.batches import build_batch_zip, refresh_batch, start_batch
from app.core.events import Event
from app.core.jobs import (
    CANCELS,
    cancel_job,
    get_broker,
    has_broker,
    release_slot,
    start_job,
    try_acquire_slot,
)
from app.core.ids import new_id
from app.db import repository as repo
from app.engines.assurance import assure
from app.engines.exporting import build_export
from app.engines.generation import run_generation
from app.engines.fidelity import compare
from app.engines.ingestion import ingest_image
from app.engines.optimization import optimize
from app.engines.parametric import GeometryError, default_rig, render_head


def _reserve_slot() -> None:
    if not try_acquire_slot():
        raise RateLimitError(
            "Too many generations are running",
            {"retry_after": 2, "limit": settings.max_concurrent_generations},
        )
from app.engines.preprocessing import preprocess_image
from app.engines.providers.discovery import discover_models
from app.engines.providers.local_manager import scan_local_runtimes
from app.engines.providers.registry import create_provider, provider_types
from app.engines.provenance import build_provenance
from app.engines.replay import build_replay
from app.engines.scene import heuristic_plan
from app.engines.semantic import build_scene_tree
from app.engines.validation import validate_svg
from app.models.schemas import (
    ApiKeyCreate,
    ApiKeyOut,
    BatchCreate,
    BatchOut,
    CompareRequest,
    ExportRequest,
    GenerationCreate,
    GenerationOut,
    HeadRenderRequest,
    HeadRenderResult,
    LocalRuntimeScanResult,
    ModelDiscoveryRequest,
    ModelDiscoveryResult,
    ModelInfo,
    OptimizeRequest,
    ProjectCreate,
    ProviderCreate,
    ProviderTestRequest,
    ProviderTestResult,
    ProviderUpdate,
    ResumeRequest,
    SaveSvgRequest,
    ValidateRequest,
)

router = APIRouter(prefix=settings.api_prefix)

# Serverless SSE streams start their generation inline. This set prevents a
# reconnecting EventSource from launching the same job twice in one instance.
_HOSTED_STARTED: set[str] = set()


def _generation_out(row: dict[str, Any]) -> GenerationOut:
    record = dict(row)
    for key in ("validation", "settings", "certificate"):
        value = record.get(key)
        if isinstance(value, str):
            try:
                record[key] = json.loads(value)
            except json.JSONDecodeError:
                record[key] = None
    return GenerationOut(**record)


@router.get("/models", response_model=list[ModelInfo])
async def models() -> list[ModelInfo]:
    providers = await repo.list_providers()
    return [
        ModelInfo(
            id=p.id,
            name=p.name,
            provider_id=p.id,
            capabilities=p.capabilities,
        )
        for p in providers
    ]


@router.get("/provider-types")
async def provider_types_route() -> list[str]:
    return provider_types()


@router.post("/keys", response_model=ApiKeyOut, status_code=201)
async def create_api_key(payload: ApiKeyCreate) -> ApiKeyOut:
    record = await repo.create_api_key(payload.name, list(payload.scopes))
    return ApiKeyOut(**record)


@router.get("/keys", response_model=list[ApiKeyOut])
async def list_api_keys() -> list[ApiKeyOut]:
    return [ApiKeyOut(**record) for record in await repo.list_api_keys()]


@router.delete("/keys/{key_id}")
async def revoke_api_key(key_id: str) -> dict[str, bool]:
    if not await repo.revoke_api_key(key_id):
        raise NotFoundError("API key not found or already revoked")
    return {"revoked": True}


@router.post("/providers/test", response_model=ProviderTestResult)
async def test_provider(payload: ProviderTestRequest) -> ProviderTestResult:
    data = payload.model_dump()
    # The settings form intentionally blanks the key field when editing so the
    # credential never round-trips through the browser. Reuse the saved key (or
    # its environment reference) so "Test connection" works for stored keys.
    if payload.provider_id and not payload.api_key and not payload.api_key_env:
        current = await repo.get_provider(payload.provider_id)
        if current is not None:
            data["api_key"] = current.get("api_key")
            data["api_key_env"] = current.get("api_key_env")
    provider = create_provider(data)
    return await provider.test_connection()


@router.post("/providers/discover-models", response_model=ModelDiscoveryResult)
async def discover_provider_models(payload: ModelDiscoveryRequest) -> ModelDiscoveryResult:
    """List the models a provider base URL advertises, using the supplied key."""
    data = payload.model_dump(mode="json")
    stored_key: str | None = None
    stored_key_env: str | None = None
    if payload.provider_id and not payload.api_key and not payload.api_key_env:
        current = await repo.get_provider(payload.provider_id)
        if current is not None:
            stored_key = current.get("api_key")
            stored_key_env = current.get("api_key_env")
    return await discover_models(data, stored_key, stored_key_env)


@router.get("/providers/local-runtimes", response_model=LocalRuntimeScanResult)
async def scan_runtimes(ports: str | None = None) -> LocalRuntimeScanResult:
    """Detect OpenAI-compatible AI runtimes listening on loopback.

    The scan always targets 127.0.0.1; ``ports`` may add extra loopback ports
    (comma-separated) beyond the well-known runtime defaults.
    """
    return await scan_local_runtimes(ports)


@router.get("/providers")
async def list_providers() -> list[dict[str, Any]]:
    return [p.model_dump(mode="json") for p in await repo.list_providers()]


@router.post("/providers", status_code=201)
async def add_provider(payload: ProviderCreate) -> dict[str, Any]:
    data = payload.model_dump(mode="json")
    adapter = create_provider(data)
    if data["type"] not in {"mock", "local-tracer"}:
        adapter.validate_url()
    if not data.get("capabilities"):
        data["capabilities"] = adapter.capabilities().model_dump(mode="json")
    return (await repo.create_provider(data)).model_dump(mode="json")


@router.patch("/providers/{provider_id}")
async def edit_provider(provider_id: str, payload: ProviderUpdate) -> dict[str, Any]:
    changes = payload.model_dump(mode="json", exclude_unset=True)
    if "api_key" in changes and changes["api_key"] is None:
        changes.pop("api_key")
    current = await repo.get_provider(provider_id)
    if current is None:
        raise NotFoundError("Provider not found")
    merged = {**current, **changes}
    adapter = create_provider(merged)
    if merged["type"] not in {"mock", "local-tracer"}:
        adapter.validate_url()
    if not merged.get("capabilities"):
        changes["capabilities"] = adapter.capabilities().model_dump(mode="json")
    updated = await repo.update_provider(provider_id, changes)
    if updated is None:
        raise NotFoundError("Provider not found")
    return updated.model_dump(mode="json")


@router.delete("/providers/{provider_id}")
async def remove_provider(provider_id: str) -> dict[str, bool]:
    if not await repo.delete_provider(provider_id):
        raise NotFoundError("Provider not found")
    return {"deleted": True}


@router.post("/projects", status_code=201)
async def add_project(payload: ProjectCreate) -> dict[str, Any]:
    return await repo.create_project(payload.title)


@router.get("/projects")
async def list_projects() -> list[dict[str, Any]]:
    return await repo.list_projects()


@router.get("/projects/{project_id}")
async def get_project(project_id: str) -> dict[str, Any]:
    project = await repo.get_project(project_id)
    if project is None:
        raise NotFoundError("Project not found")
    return {
        **project,
        "images": await repo.list_images(project_id),
        "generations": await repo.list_generations(project_id),
    }


@router.patch("/projects/{project_id}")
async def rename_project(project_id: str, payload: ProjectCreate) -> dict[str, Any]:
    project = await repo.update_project(project_id, payload.title)
    if project is None:
        raise NotFoundError("Project not found")
    return project


@router.delete("/projects/{project_id}")
async def remove_project(project_id: str) -> dict[str, bool]:
    if not await repo.delete_project(project_id):
        raise NotFoundError("Project not found")
    return {"deleted": True}


@router.post("/images", status_code=201)
async def upload_image(
    project_id: str = Form(...), file: UploadFile = File(...)
) -> dict[str, Any]:
    if await repo.get_project(project_id) is None:
        raise NotFoundError("Project not found")
    data = await file.read()
    ingested = ingest_image(data, file.filename or "upload")
    image_id = new_id("img")
    target_dir = settings.images_dir / image_id
    target_dir.mkdir(parents=True, exist_ok=True)
    original_path = target_dir / f"original.{ingested.extension}"
    original_path.write_bytes(ingested.data)
    record = await repo.create_image(
        {
            "id": image_id,
            "project_id": project_id,
            "filename": ingested.filename,
            "path": str(original_path),
            "mime": ingested.mime,
            "size": len(ingested.data),
            "width": ingested.width,
            "height": ingested.height,
        }
    )
    return record


@router.get("/images/{image_id}")
async def get_image(image_id: str) -> dict[str, Any]:
    image = await repo.get_image(image_id)
    if image is None:
        raise NotFoundError("Image not found")
    return image


@router.get("/images/{image_id}/file")
async def image_file(image_id: str) -> FileResponse:
    image = await repo.get_image(image_id)
    if image is None:
        raise NotFoundError("Image not found")
    return FileResponse(image["path"], media_type=image["mime"])


@router.post("/images/{image_id}/preprocess")
async def preprocess(
    image_id: str,
    profile: str = "reference",
    auto_crop: bool = False,
    deskew: bool = False,
    remove_background: bool = False,
    upscale: int = 1,
) -> dict[str, Any]:
    image = await repo.get_image(image_id)
    if image is None:
        raise NotFoundError("Image not found")
    with open(image["path"], "rb") as handle:
        data = handle.read()
    ingested = ingest_image(data, image["filename"])
    result = preprocess_image(
        ingested,
        image_id,
        profile,
        auto_crop=auto_crop,
        deskew=deskew,
        remove_background=remove_background,
        upscale=upscale,
    )
    await repo.set_image_transform(image_id, result.metadata.model_dump())
    return {
        "metadata": result.metadata.model_dump(),
        "previewDataUrl": result.preview_data_url,
    }


@router.post("/generations", status_code=201, response_model=GenerationOut)
async def create_generation(payload: GenerationCreate) -> GenerationOut:
    if await repo.get_project(payload.project_id) is None:
        raise NotFoundError("Project not found")
    if await repo.get_image(payload.image_id) is None:
        raise NotFoundError("Image not found")
    provider_record = await repo.get_provider(payload.provider_id)
    if provider_record is None:
        raise NotFoundError("Provider not found")
    if not create_provider(provider_record).capabilities().image_input:
        raise ValidationError("Selected provider does not accept image input")
    generation_id = new_id("gen")
    _reserve_slot()
    try:
        record = await repo.create_generation(
            {
                "id": generation_id,
                "project_id": payload.project_id,
                "image_id": payload.image_id,
                "provider_id": payload.provider_id,
                "status": "queued",
                "mode": payload.settings.mode,
                "settings": payload.settings.model_dump(mode="json"),
            }
        )
        await repo.update_generation(generation_id, {"status": "queued"})
        # On serverless hosting a fire-and-forget task can be frozen as soon as
        # this response ends. The SSE stream starts the work inside its own
        # long-lived request instead (see generation_events).
        if not is_hosted():
            start_job(generation_id)
    except BaseException:
        release_slot()
        raise
    return _generation_out(record)


@router.post("/batches", response_model=BatchOut, status_code=201)
async def create_batch(payload: BatchCreate) -> BatchOut:
    if await repo.get_project(payload.project_id) is None:
        raise NotFoundError("Project not found")
    provider_record = await repo.get_provider(payload.provider_id)
    if provider_record is None:
        raise NotFoundError("Provider not found")
    for image_id in payload.image_ids:
        if await repo.get_image(image_id) is None:
            raise NotFoundError(f"Image not found: {image_id}")
    batch = await repo.create_batch(
        payload.project_id,
        payload.provider_id,
        payload.settings.model_dump(mode="json"),
        list(payload.output_formats),
        list(payload.image_ids),
        jobs=payload.jobs,
    )
    start_batch(batch["id"])
    return BatchOut(**batch)


@router.get("/batches/{batch_id}", response_model=BatchOut)
async def get_batch(batch_id: str) -> BatchOut:
    batch = await refresh_batch(batch_id)
    if batch is None:
        raise NotFoundError("Batch not found")
    return BatchOut(**batch)


@router.get("/batches/{batch_id}/download")
async def download_batch(batch_id: str) -> Response:
    batch = await refresh_batch(batch_id)
    if batch is None:
        raise NotFoundError("Batch not found")
    generations: dict[str, dict[str, Any]] = {}
    for item in batch["items"]:
        generation_id = item.get("generation_id")
        if generation_id and generation_id not in generations:
            generation = await repo.get_generation(generation_id)
            if generation is not None:
                generations[generation_id] = generation
    payload = build_batch_zip(batch, generations)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="batch-{batch_id}.zip"'},
    )


@router.get("/generations/{generation_id}", response_model=GenerationOut)
async def get_generation(generation_id: str) -> GenerationOut:
    generation = await repo.get_generation(generation_id)
    if generation is None:
        raise NotFoundError("Generation not found")
    return _generation_out(generation)


@router.patch("/generations/{generation_id}/svg")
async def save_generation_svg(
    generation_id: str, payload: SaveSvgRequest
) -> dict[str, Any]:
    """Persist a sanitised manual edit as a new, immutable revision."""
    if await repo.get_generation(generation_id) is None:
        raise NotFoundError("Generation not found")
    checked = validate_svg(payload.svg, repair=False)
    if not checked.valid or not checked.sanitized_svg:
        raise ValidationError("Refusing to save unsafe SVG")
    revision = await repo.add_revision(generation_id, payload.label, checked.sanitized_svg)
    await repo.update_generation(
        generation_id,
        {
            "svg": checked.sanitized_svg,
            "validation": checked.model_dump(mode="json"),
            "certificate": None,
        },
    )
    return {"revision": revision, "svg": checked.sanitized_svg}


@router.get("/generations/{generation_id}/revisions")
async def list_generation_revisions(generation_id: str) -> list[dict[str, Any]]:
    if await repo.get_generation(generation_id) is None:
        raise NotFoundError("Generation not found")
    return await repo.list_revisions(generation_id)


@router.post("/generations/{generation_id}/revisions/{revision_id}/restore")
async def restore_generation_revision(
    generation_id: str, revision_id: str
) -> dict[str, Any]:
    generation = await repo.get_generation(generation_id)
    if generation is None:
        raise NotFoundError("Generation not found")
    revision = await repo.get_revision(generation_id, revision_id)
    if revision is None:
        raise NotFoundError("Revision not found")
    # Restoring never mutates history: it creates a new revision whose content
    # matches the selected one.
    restored = await repo.add_revision(
        generation_id, f"restored-from:{revision_id}", revision["svg"]
    )
    await repo.update_generation(
        generation_id, {"svg": revision["svg"], "certificate": None}
    )
    return {"revision": restored, "svg": revision["svg"]}


@router.get("/generations")
async def list_generations(project_id: str | None = None) -> list[dict[str, Any]]:
    rows = await repo.list_generations(project_id)
    return [
        {
            **row,
            "settings": json.loads(row.get("settings") or "{}"),
            "certificate": json.loads(row["certificate"]) if row.get("certificate") else None,
        }
        for row in rows
    ]


@router.get("/generations/{generation_id}/events")
async def generation_events(
    generation_id: str, request: Request, lastEventId: str | None = None
) -> StreamingResponse:
    if await repo.get_generation(generation_id) is None:
        raise NotFoundError("Generation not found")
    header_seq = request.headers.get("last-event-id")
    # Native EventSource sends Last-Event-ID on reconnect; prefer it over a
    # stale query parameter so reconnects resume instead of replaying from 0.
    raw_seq = header_seq or lastEventId or "0"
    try:
        after_seq = max(0, int(raw_seq))
    except ValueError:
        after_seq = 0

    async def stream():
        task: asyncio.Task[None] | None = None
        if (
            is_hosted()
            and generation_id not in _HOSTED_STARTED
            and not has_broker(generation_id)
        ):
            record = await repo.get_generation(generation_id)
            if record is not None and record.get("status") == "queued":
                _HOSTED_STARTED.add(generation_id)
                broker = get_broker(generation_id)
                cancel_event = asyncio.Event()
                CANCELS[generation_id] = cancel_event

                async def run_inline() -> None:
                    try:
                        await run_generation(generation_id, broker, cancel_event)
                    except Exception as exc:  # pragma: no cover - defensive
                        broker.emit("generation.failed", {"message": str(exc)[:400]})
                        broker.finish()

                # Keep the work inside this request: serverless hosts may freeze
                # fire-and-forget tasks as soon as the POST response is sent.
                task = asyncio.create_task(run_inline())
        try:
            stored = await repo.get_events(generation_id, after_seq)
            last_sent = after_seq
            for item in stored:
                last_sent = max(last_sent, item["seq"])
                yield Event.from_wire(item).to_sse()
            if has_broker(generation_id):
                broker = get_broker(generation_id)
                async for event in broker.stream(last_sent):
                    if event.type == "heartbeat":
                        yield ": keepalive\n\n"
                        continue
                    last_sent = max(last_sent, event.seq)
                    yield event.to_sse()
        finally:
            if task is not None:
                CANCELS.pop(generation_id, None)
                _HOSTED_STARTED.discard(generation_id)
                release_slot()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/generations/{generation_id}/replay")
async def generation_replay(generation_id: str) -> dict[str, Any]:
    return build_replay(await repo.get_events(generation_id))


@router.post("/generations/{generation_id}/cancel")
async def cancel_generation(generation_id: str) -> dict[str, bool]:
    if await repo.get_generation(generation_id) is None:
        raise NotFoundError("Generation not found")
    return {"cancelled": cancel_job(generation_id)}


@router.post("/generations/{generation_id}/resume", status_code=201)
async def resume_generation(
    generation_id: str, payload: ResumeRequest
) -> GenerationOut:
    previous = await repo.get_generation(generation_id)
    if previous is None:
        raise NotFoundError("Generation not found")
    candidate = payload.last_valid_svg or previous.get("svg") or previous.get("raw_output") or ""
    if not candidate:
        raise ValidationError("No recoverable output is available")
    new_id_value = new_id("gen")
    _reserve_slot()
    try:
        record = await repo.create_generation(
            {
                "id": new_id_value,
                "project_id": previous["project_id"],
                "image_id": previous["image_id"],
                "provider_id": previous["provider_id"],
                "status": "queued",
                "mode": previous["mode"],
                "settings": previous["settings"],
                "raw_output": candidate,
            }
        )
        # persist the seeded buffer before the worker starts
        await repo.update_generation(
            new_id_value, {"status": "queued", "raw_output": candidate}
        )
        start_job(new_id_value)
    except BaseException:
        release_slot()
        raise
    return _generation_out(record)


@router.post("/svg/validate")
async def validate(payload: ValidateRequest) -> dict[str, Any]:
    return validate_svg(payload.svg, payload.repair).model_dump(mode="json")


@router.post("/svg/repair")
async def repair(payload: ValidateRequest) -> dict[str, Any]:
    return validate_svg(payload.svg, repair=True).model_dump(mode="json")


@router.post("/svg/optimize")
async def optimize_route(payload: OptimizeRequest) -> dict[str, Any]:
    return optimize(payload.svg, payload.preset)


@router.post("/svg/compare")
async def compare_route(payload: CompareRequest) -> dict[str, Any]:
    return {
        "metrics": compare(payload.original_data_url, payload.rendered_data_url),
        "notes": [
            "Descriptive diagnostics only; these metrics do not establish semantic fidelity."
        ],
    }


@router.post("/svg/scene")
async def scene_route(image_id: str) -> dict[str, Any]:
    image = await repo.get_image(image_id)
    if image is None:
        raise NotFoundError("Image not found")
    transform = image.get("transform")
    metadata = None
    if transform:
        from app.models.schemas import TransformMetadata

        metadata = TransformMetadata(**transform)
    return heuristic_plan(image["path"], metadata).model_dump(mode="json")


@router.post("/svg/layers")
async def layers_route(payload: ValidateRequest) -> dict[str, Any]:
    return build_scene_tree(payload.svg)


@router.get("/head/default")
async def head_default() -> dict[str, Any]:
    """The canonical rig, generated server-side so constants have one source."""
    return default_rig().model_dump(mode="json")


@router.post("/head/render")
async def head_render(payload: HeadRenderRequest) -> dict[str, Any]:
    """Render a parametric head and certify it through the existing artifact Brain."""
    try:
        rendered = render_head(payload.rig)
    except GeometryError as exc:
        raise ValidationError(str(exc)) from exc

    settings = payload.settings
    provenance = build_provenance(
        generation_id=rendered.digest,
        settings={**settings.model_dump(mode="json"), "rigDigest": rendered.digest},
        mode="parametric-head",
    )
    try:
        outcome = assure(
            rendered.svg,
            settings,
            provenance=provenance,
            source_label="parametric head rig",
        )
    except (ET.ParseError, DefusedXmlException) as exc:
        raise ValidationError("Rig produced an unparseable SVG") from exc
    return HeadRenderResult(
        svg=outcome.svg,
        digest=rendered.digest,
        geometry=rendered.geometry,
        certificate=outcome.certificate.model_dump(mode="json", by_alias=True),
        warnings=outcome.warnings,
    ).model_dump(mode="json")


@router.post("/export")
async def export(payload: ExportRequest) -> dict[str, Any]:
    provenance: dict[str, Any] | None = None
    if payload.generation_id:
        # Read the record server-side: the client never asserts the provider or model.
        generation = await repo.get_generation(payload.generation_id)
        if generation is not None:
            stored = generation.get("settings") or {}
            if isinstance(stored, str):
                try:
                    stored = json.loads(stored)
                except json.JSONDecodeError:
                    stored = {}
            provider = await repo.get_provider(generation["provider_id"]) or {}
            provenance = build_provenance(
                generation_id=generation["id"],
                settings=stored,
                provider={"id": provider.get("id"), "type": provider.get("type"), "model_id": provider.get("model_id")},
                mode=generation.get("mode"),
            )
    try:
        return build_export(
            payload.svg,
            payload.format,
            payload.project,
            provenance=provenance,
            dpi=payload.dpi,
            units=payload.units,
            bleed_mm=payload.bleed_mm,
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
