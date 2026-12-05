"""In-process job registry with bounded state and bounded concurrency."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from typing import Any

from app.config import settings
from app.core.events import EventBroker

BROKERS: dict[str, EventBroker] = {}
CANCELS: dict[str, asyncio.Event] = {}
TASKS: dict[str, asyncio.Task[Any]] = {}
# A small LRU lets late SSE subscribers replay the terminal event after the
# worker has released its registry entries.
RECENT_BROKERS: OrderedDict[str, EventBroker] = OrderedDict()
RECENT_LIMIT = 8
_active = 0


def try_acquire_slot() -> bool:
    """Reserve a generation slot without blocking; false means retry later.

    Check and increment happen without an await, so the counter is atomic with
    respect to other coroutines on the single process event loop.
    """
    global _active
    if _active >= settings.max_concurrent_generations:
        return False
    _active += 1
    return True


def release_slot() -> None:
    global _active
    _active = max(0, _active - 1)


def active_slots() -> int:
    return _active


def reset_slots() -> None:
    """Test-only reset for isolated fixtures."""
    global _active
    _active = 0


def get_broker(job_id: str) -> EventBroker:
    if job_id in BROKERS:
        return BROKERS[job_id]
    if job_id in RECENT_BROKERS:
        RECENT_BROKERS.move_to_end(job_id)
        return RECENT_BROKERS[job_id]
    broker = EventBroker(job_id)
    BROKERS[job_id] = broker
    return broker


def has_broker(job_id: str) -> bool:
    return job_id in BROKERS or job_id in RECENT_BROKERS


def _retire(job_id: str) -> None:
    broker = BROKERS.pop(job_id, None)
    if broker is not None:
        RECENT_BROKERS[job_id] = broker
        RECENT_BROKERS.move_to_end(job_id)
        while len(RECENT_BROKERS) > RECENT_LIMIT:
            RECENT_BROKERS.popitem(last=False)
    CANCELS.pop(job_id, None)
    TASKS.pop(job_id, None)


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
        finally:
            _retire(job_id)
            release_slot()

    task = asyncio.create_task(runner())
    TASKS[job_id] = task
    return task


def cancel_job(job_id: str) -> bool:
    event = CANCELS.get(job_id)
    if event is None:
        return False
    event.set()
    return True
