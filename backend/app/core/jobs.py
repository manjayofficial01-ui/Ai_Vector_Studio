"""In-process job registry. Replace with Redis-backed streams for multi-worker deployment."""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.events import EventBroker

BROKERS: dict[str, EventBroker] = {}
CANCELS: dict[str, asyncio.Event] = {}
TASKS: dict[str, asyncio.Task[Any]] = {}


def get_broker(job_id: str) -> EventBroker:
    if job_id not in BROKERS:
        BROKERS[job_id] = EventBroker(job_id)
    return BROKERS[job_id]


def has_broker(job_id: str) -> bool:
    return job_id in BROKERS


def start_job(job_id: str) -> asyncio.Task[Any]:
    from app.db import repository as repo
    from app.engines.generation import run_generation

    broker = get_broker(job_id)
    cancel_event = asyncio.Event()
    CANCELS[job_id] = cancel_event

    async def runner() -> None:
        try:
            await run_generation(job_id, broker, cancel_event)
        except asyncio.CancelledError:
            event = broker.emit("generation.cancelled", {"message": "task cancelled"})
            try:
                await repo.append_event(event)
            except Exception:
                pass
            broker.finish()
        except Exception as exc:
            event = broker.emit(
                "generation.failed", {"message": f"Unhandled generation error: {exc}"}
            )
            try:
                await repo.append_event(event)
                await repo.update_generation(
                    job_id, {"status": "failed", "error": str(exc)[:400]}
                )
            except Exception:
                pass
            broker.finish()

    task = asyncio.create_task(runner())
    TASKS[job_id] = task
    return task


def cancel_job(job_id: str) -> bool:
    event = CANCELS.get(job_id)
    if event is None:
        return False
    event.set()
    return True
