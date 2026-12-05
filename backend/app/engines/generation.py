"""Async generation orchestrator with real streaming, takes and recovery."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.core.events import EventBroker
from app.core.ids import new_id
from app.db import repository as repo
from app.engines.assurance import assure
from app.engines.continuation import decide_continuation, safe_merge
from app.engines.ingestion import IngestedImage
from app.engines.preprocessing import preprocess_image
from app.engines.providers.base import GenerationRequest
from app.engines.providers.registry import create_provider
from app.engines.prompting import build_prompts
from app.engines.provenance import build_provenance
from app.engines.scene import build_visual_guide, heuristic_plan, plan_to_text, provider_plan
from app.engines.svg_security import sanitize_svg
from app.engines.validation import validate_svg
from app.models.schemas import GenerationSettings

CHECKPOINT_CHARS = 3_000


async def cancellable_chunks(stream: Any, cancel_event: asyncio.Event) -> Any:
    """Yield provider chunks while checking cancellation every 500 ms.

    The read task is never cancelled on a timeout, so a slow provider connect
    is not broken by the polling loop.
    """
    iterator = stream.__aiter__()
    next_task: asyncio.Task[Any] | None = None
    try:
        while True:
            if cancel_event.is_set():
                return
            if next_task is None:
                next_task = asyncio.ensure_future(iterator.__anext__())
            cancel_task = asyncio.ensure_future(cancel_event.wait())
            done, _ = await asyncio.wait(
                {next_task, cancel_task},
                timeout=0.5,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not cancel_task.done():
                cancel_task.cancel()
            if cancel_task.done() and not cancel_task.cancelled() and cancel_task.result():
                next_task.cancel()
                return
            if next_task in done:
                completed = next_task
                next_task = None
                try:
                    yield completed.result()
                except StopAsyncIteration:
                    return
    finally:
        if next_task is not None and not next_task.done():
            next_task.cancel()
        close = getattr(iterator, "aclose", None)
        if close:
            try:
                await close()
            except Exception:
                pass


async def _emit(broker: EventBroker, type_: str, data: dict[str, Any] | None = None) -> None:
    event = broker.emit(type_, data)
    try:
        await repo.append_event(event)
    except Exception:
        # An event persistence failure must never break an active generation.
        pass


async def run_generation(
    generation_id: str,
    broker: EventBroker,
    cancel_event: asyncio.Event,
) -> None:
    generation = await repo.get_generation(generation_id)
    if generation is None:
        await _emit(broker, "generation.failed", {"message": "Generation not found"})
        broker.finish()
        return

    image_record = await repo.get_image(generation["image_id"])
    provider_record = await repo.get_provider(generation["provider_id"])
    if image_record is None or provider_record is None:
        message = "Referenced image or provider no longer exists"
        await repo.update_generation(generation_id, {"status": "failed", "error": message})
        await _emit(broker, "generation.failed", {"message": message})
        broker.finish()
        return

    stored_settings = generation.get("settings") or {}
    if isinstance(stored_settings, str):
        try:
            stored_settings = json.loads(stored_settings)
        except json.JSONDecodeError:
            stored_settings = {}
    settings_model = GenerationSettings(**stored_settings)
    started = time.monotonic()
    await _emit(
        broker,
        "job.started",
        {
            "generationId": generation_id,
            "mode": settings_model.mode,
            "mock": provider_record.get("type") == "mock",
        },
    )

    try:
        with open(image_record["path"], "rb") as handle:
            data = handle.read()
        ingested = IngestedImage(
            data=data,
            filename=image_record["filename"],
            mime=image_record["mime"],
            extension=image_record["filename"].rsplit(".", 1)[-1],
            width=image_record["width"],
            height=image_record["height"],
            format=image_record["mime"],
            orientation_applied=False,
        )
        processed = preprocess_image(
            ingested,
            image_record["id"],
            provider_record.get("preprocessing_profile", "reference"),
            (provider_record.get("extra") or {}).get("preprocessing"),
        )
        await repo.set_image_transform(image_record["id"], processed.metadata.model_dump())
        await _emit(
            broker,
            "image.preprocessed",
            {"metadata": processed.metadata.model_dump(), "preview": processed.preview_data_url},
        )
    except Exception as exc:
        message = f"Preprocessing failed: {exc}"
        await repo.update_generation(generation_id, {"status": "failed", "error": message})
        await _emit(broker, "generation.failed", {"message": message})
        broker.finish()
        return

    try:
        provider = create_provider(provider_record)
        capabilities = provider.capabilities()
    except Exception as exc:
        message = f"Provider setup failed: {exc}"
        await repo.update_generation(generation_id, {"status": "failed", "error": message})
        await _emit(broker, "generation.failed", {"message": message})
        broker.finish()
        return

    await _emit(
        broker,
        "model.connected",
        {
            "providerId": provider_record["id"],
            "model": provider_record.get("model_id"),
            "capabilities": capabilities.model_dump(),
            "mock": capabilities.mock,
        },
    )

    scene_text = None
    if settings_model.scene_plan:
        plan = heuristic_plan(processed.path, processed.metadata)
        if capabilities.structured_output:
            plan_request = GenerationRequest(
                image_path=processed.path,
                metadata=processed.metadata,
                system_prompt=(
                    "Describe only observable visual attributes. Return a concise JSON object with "
                    "category, canvas, objects, background, layer_order, dominant_colors, gradients, "
                    "text_content, complexity and uncertainties. No chain-of-thought."
                ),
                user_prompt="Return the JSON scene plan for this image.",
                settings=settings_model,
                max_output_tokens=800,
                temperature=0.0,
            )
            plan = await provider_plan(provider, plan_request, plan)
        scene_text = plan_to_text(plan)
        await _emit(
            broker,
            "generation.metrics",
            {"scenePlan": plan.model_dump(), "estimated": True, "providerPlanned": capabilities.structured_output},
        )

    visual_guide = None
    if (
        not capabilities.native_svg
        and not capabilities.mock
        and provider_record.get("type") != "local-tracer"
    ):
        try:
            visual_guide = build_visual_guide(Path(image_record["path"]), processed.metadata)
        except Exception:
            visual_guide = None

    prompts = build_prompts(
        settings_model,
        capabilities,
        provider_record.get("system_prompt"),
        scene_text,
        metadata=processed.metadata,
        visual_guide=visual_guide,
    )

    raw = generation.get("raw_output") or ""
    resuming = bool(raw)
    take = 0
    budget = min(
        settings_model.continuation_limit or settings.max_generation_takes,
        settings.max_generation_takes,
    )
    last_finish: str | None = None
    status = "incomplete"
    total_chars_seen = 0
    limit_reason: str | None = None
    next_checkpoint = CHECKPOINT_CHARS
    last_usage: dict[str, Any] | None = None
    suffix: str | None = None
    cancelled = False

    while take < budget:
        if cancel_event.is_set():
            cancelled = True
            break
        take += 1
        if take > 1 or resuming:
            await _emit(
                broker,
                "continuation.started",
                {"take": take, "reason": "resume-from-checkpoint" if resuming else "previous output incomplete"},
            )
            await repo.update_generation(generation_id, {"take_count": take})
            if resuming and suffix is None:
                suffix = raw[-2400:] + "\n\nContinue the SVG exactly where it stopped. Output only the remaining SVG content."

        request = GenerationRequest(
            image_path=processed.path,
            metadata=processed.metadata,
            system_prompt=prompts.system_prompt,
            user_prompt=prompts.user_prompt,
            settings=settings_model,
            max_output_tokens=prompts.max_output_tokens,
            temperature=prompts.temperature,
            continuation=suffix,
            seed=settings_model.seed,
            extra=provider_record.get("extra") or {},
            original_image_path=Path(image_record["path"]),
        )

        response_bytes = 0
        deadline = started + settings.max_generation_seconds
        try:
            async for chunk in cancellable_chunks(provider.stream(request), cancel_event):
                if cancel_event.is_set():
                    cancelled = True
                    break
                if time.monotonic() > deadline:
                    limit_reason = "deadline"
                    break
                if not chunk.delta:
                    if chunk.usage:
                        last_usage = chunk.usage
                    if chunk.finish_reason:
                        last_finish = chunk.finish_reason
                    continue
                delta = chunk.delta
                if not delta:
                    continue
                response_bytes += len(delta.encode("utf-8"))
                if response_bytes > settings.provider_max_response_bytes:
                    limit_reason = "response-size"
                    break

                if take == 1 and not resuming:
                    raw += delta
                else:
                    try:
                        raw = safe_merge(raw, delta)
                    except ValueError:
                        # A duplicate root is unrecoverable for this take.
                        last_finish = "invalid-merge"
                        break

                total_chars_seen += len(delta)
                elapsed = max(0.001, time.monotonic() - started)
                await _emit(
                    broker,
                    "generation.delta",
                    {
                        "delta": delta,
                        "offset": len(raw),
                        "chars": total_chars_seen,
                        "tokens": last_usage.get("completionTokens") if last_usage else None,
                        "tokensEstimated": not (last_usage and last_usage.get("estimated") is False),
                        "charsPerSecond": round(total_chars_seen / elapsed, 1),
                        "take": take,
                    },
                )
                if chunk.usage:
                    last_usage = chunk.usage
                    await _emit(
                        broker,
                        "generation.metrics",
                        {"usage": chunk.usage, "elapsedMs": round(elapsed * 1000)},
                    )
                if chunk.finish_reason:
                    last_finish = chunk.finish_reason

                if len(raw) >= next_checkpoint:
                    next_checkpoint += CHECKPOINT_CHARS
                    preview = None
                    try:
                        checked = sanitize_svg(raw)
                        if not checked.errors and checked.svg:
                            preview = checked.svg
                    except Exception:
                        preview = None
                    await _emit(
                        broker,
                        "generation.checkpoint",
                        {"offset": len(raw), "take": take, "hasPreview": preview is not None},
                    )
                    if preview:
                        await repo.add_checkpoint(generation_id, broker.seq, len(raw), preview)
        except asyncio.CancelledError:
            cancelled = True
            break
        except Exception as exc:
            message = f"Provider generation failed: {exc}"
            details = getattr(exc, "details", None)
            if isinstance(details, dict):
                reason = details.get("detail") or details.get("message")
                if reason:
                    message = f"{message}: {reason}"
            await repo.update_generation(
                generation_id,
                {
                    "status": "failed",
                    "error": message,
                    "raw_output": raw,
                    "take_count": take,
                },
            )
            await _emit(broker, "generation.failed", {"message": message, "recoverable": bool(raw)})
            broker.finish()
            return

        if cancelled or limit_reason:
            break

        decision = decide_continuation(
            raw,
            last_finish,
            capabilities,
            settings_model,
            take,
            budget,
        )
        if decision.action == "done":
            status = "completed"
            break
        if decision.action in {"incomplete", "blocked"}:
            status = "incomplete"
            if decision.action == "blocked":
                await _emit(
                    broker,
                    "validation.warning",
                    {"code": "continuation-unsupported", "message": decision.reason},
                )
            break
        suffix = decision.suffix_prompt
        last_finish = None

    if limit_reason:
        status = "incomplete"
        await _emit(
            broker,
            "validation.warning",
            {
                "code": "generation-limit",
                "reason": limit_reason,
                "offset": len(raw),
                "take": take,
            },
        )

    if cancelled:
        status = "cancelled"
        await repo.update_generation(
            generation_id,
            {"status": status, "raw_output": raw, "take_count": take},
        )
        await _emit(broker, "generation.cancelled", {"offset": len(raw), "take": take})
        broker.finish()
        return

    await _emit(broker, "validation.started", {"bytes": len(raw.encode("utf-8"))})
    validation = validate_svg(raw, repair=settings_model.auto_repair)
    final_svg = validation.sanitized_svg
    certificate: dict[str, Any] | None = None
    if final_svg:
        # Deterministic assurance: optimise, enforce the palette, add accessible
        # semantics and provenance, then measure what is actually published.
        outcome = assure(
            final_svg,
            settings_model,
            reference_path=processed.path,
            provenance=build_provenance(
                generation_id=generation_id,
                settings=settings_model.model_dump(mode="json"),
                provider={"id": provider_record.get("id"), "type": provider_record.get("type"), "model_id": provider_record.get("model_id")},
            ),
            source_label=image_record["filename"],
        )
        final_svg = outcome.svg
        certificate = outcome.certificate.model_dump(mode="json", by_alias=True)
        for warning in outcome.warnings:
            await _emit(broker, "validation.warning", {"code": "assurance", "message": warning})
        await _emit(broker, "generation.metrics", {"certificate": certificate})
        await repo.add_revision(generation_id, "generated", final_svg)
    for issue in validation.issues:
        if issue.severity == "warning":
            await _emit(
                broker,
                "validation.warning",
                {"code": issue.code, "message": issue.message},
            )

    if validation.valid and validation.complete and status == "completed":
        final_status = "completed"
    elif validation.valid and final_svg:
        final_status = "incomplete"
    else:
        final_status = "failed"

    await repo.update_generation(
        generation_id,
        {
            "status": final_status,
            "raw_output": raw,
            "svg": final_svg,
            "validation": validation.model_dump(mode="json"),
            "certificate": certificate,
            "take_count": take,
            "error": None if final_status != "failed" else "Generated output did not validate",
        },
    )
    await _emit(
        broker,
        "generation.completed" if final_status == "completed" else "generation.failed",
        {
            "status": final_status,
            "bytes": len((final_svg or "").encode("utf-8")),
            "take": take,
            "complete": validation.complete,
            "mock": capabilities.mock,
        },
    )
    broker.finish()
