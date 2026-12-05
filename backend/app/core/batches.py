"""Batch orchestration and downloadable result bundles.

Batches reuse the normal generation pipeline, so every item gets the same
sanitizer, assurance pass, certificate and provider limits as an interactive
run. The runner only schedules and observes; it never writes SVG directly.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import zipfile
from typing import Any

from app.config import settings
from app.core.ids import new_id
from app.core.jobs import release_slot, start_job, try_acquire_slot
from app.db import repository as repo
from app.engines.exporting import build_export

TERMINAL = {"completed", "failed", "cancelled"}
BATCH_TASKS: set[asyncio.Task[Any]] = set()


def start_batch(batch_id: str) -> asyncio.Task[Any]:
    task = asyncio.create_task(run_batch(batch_id))
    BATCH_TASKS.add(task)
    task.add_done_callback(BATCH_TASKS.discard)
    return task


async def _refresh_batch_status(batch_id: str) -> None:
    batch = await repo.get_batch(batch_id)
    if batch is None:
        return
    statuses = [item["status"] for item in batch["items"]]
    if any(status in {"queued", "running"} for status in statuses):
        status = "running"
    elif statuses and all(status == "completed" for status in statuses):
        status = "completed"
    elif any(status == "completed" for status in statuses):
        status = "partial"
    else:
        status = "failed"
    await repo.update_batch(batch_id, {"status": status})


async def refresh_batch(batch_id: str) -> dict[str, Any] | None:
    """Reconcile item rows with generation rows after a restart or late poll."""
    batch = await repo.get_batch(batch_id)
    if batch is None:
        return None
    changed = False
    for item in batch["items"]:
        if item["status"] in TERMINAL or not item.get("generation_id"):
            continue
        generation = await repo.get_generation(item["generation_id"])
        if generation is None:
            continue
        if generation["status"] in TERMINAL:
            await repo.update_batch_item(
                item["id"],
                {
                    "status": generation["status"],
                    "error": generation.get("error"),
                },
            )
            changed = True
    if changed:
        await _refresh_batch_status(batch_id)
        return await repo.get_batch(batch_id)
    return batch


async def _run_item(item: dict[str, Any], batch: dict[str, Any]) -> None:
    acquired = False
    started = False
    try:
        while not try_acquire_slot():
            await asyncio.sleep(0.5)
        acquired = True
        generation_id = new_id("gen")
        settings_payload = batch.get("settings") or {}
        await repo.create_generation(
            {
                "id": generation_id,
                "project_id": batch["project_id"],
                "image_id": item["image_id"],
                "provider_id": batch["provider_id"],
                "status": "queued",
                "mode": settings_payload.get("mode", "auto"),
                "settings": settings_payload,
            }
        )
        await repo.update_batch_item(
            item["id"], {"generation_id": generation_id, "status": "running"}
        )
        await repo.update_generation(generation_id, {"status": "queued"})
        start_job(generation_id)
        started = True

        while True:
            generation = await repo.get_generation(generation_id)
            if generation is None:
                raise RuntimeError("Batch generation row disappeared")
            if generation["status"] in TERMINAL:
                await repo.update_batch_item(
                    item["id"],
                    {
                        "status": generation["status"],
                        "error": generation.get("error"),
                    },
                )
                return
            await asyncio.sleep(0.5)
    except Exception as exc:  # item failure must not kill the batch
        await repo.update_batch_item(
            item["id"], {"status": "failed", "error": str(exc)[:400]}
        )
    finally:
        if acquired and not started:
            release_slot()


async def run_batch(batch_id: str) -> None:
    batch = await repo.get_batch(batch_id)
    if batch is None:
        return
    await repo.update_batch(batch_id, {"status": "running"})
    jobs = max(1, min(int(batch.get("jobs") or 2), settings.max_concurrent_generations))
    semaphore = asyncio.Semaphore(jobs)

    async def guarded(item: dict[str, Any]) -> None:
        async with semaphore:
            await _run_item(item, batch)

    try:
        await asyncio.gather(*(guarded(item) for item in batch["items"]))
    finally:
        await _refresh_batch_status(batch_id)


def build_batch_zip(batch: dict[str, Any], generations: dict[str, dict[str, Any]]) -> bytes:
    """Create a zip of requested exports plus a manifest with certificates."""
    buffer = io.BytesIO()
    manifest: dict[str, Any] = {
        "batch": {
            "id": batch["id"],
            "project_id": batch["project_id"],
            "provider_id": batch["provider_id"],
            "settings": batch.get("settings", {}),
            "output_formats": batch.get("output_formats", ["svg"]),
            "status": batch.get("status"),
        },
        "items": [],
    }
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in batch["items"]:
            generation = generations.get(item.get("generation_id") or "")
            entry = {
                "image_id": item["image_id"],
                "generation_id": item.get("generation_id"),
                "status": item["status"],
                "error": item.get("error"),
                "files": [],
            }
            if generation and generation.get("svg") and item["status"] == "completed":
                svg = generation["svg"]
                base = f"{item['image_id']}-{generation['id']}"
                for format_ in batch.get("output_formats", ["svg"]):
                    try:
                        result = build_export(svg, format_, filename=base)
                    except Exception as exc:
                        entry.setdefault("export_errors", []).append(
                            {"format": format_, "error": str(exc)}
                        )
                        continue
                    content = result["content"]
                    payload = (
                        base64.b64decode(content)
                        if result.get("encoding") == "base64"
                        else content.encode("utf-8")
                    )
                    archive.writestr(result["filename"], payload)
                    entry["files"].append(result["filename"])
                entry["certificate"] = generation.get("certificate")
            manifest["items"].append(entry)
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, indent=2, sort_keys=True, default=str),
        )
    return buffer.getvalue()
