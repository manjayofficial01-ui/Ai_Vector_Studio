"""Normalized generation event contract."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

EVENT_TYPES = frozenset(
    {
        "job.started",
        "job.queued",
        "image.preprocessed",
        "model.connected",
        "generation.delta",
        "generation.metrics",
        "generation.checkpoint",
        "preview.updated",
        "continuation.started",
        "validation.started",
        "validation.warning",
        "repair.started",
        "generation.completed",
        "generation.cancelled",
        "generation.failed",
    }
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Event:
    job_id: str
    seq: int
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    ts: str = field(default_factory=utc_now)

    def to_wire(self) -> dict[str, Any]:
        return {
            "jobId": self.job_id,
            "seq": self.seq,
            "type": self.type,
            "ts": self.ts,
            "data": self.data,
        }

    @classmethod
    def from_wire(cls, payload: dict[str, Any]) -> "Event":
        """Read back the repository's wire-shaped event payload."""
        return cls(
            job_id=str(payload.get("jobId") or payload.get("job_id") or ""),
            seq=int(payload.get("seq") or 0),
            type=str(payload.get("type") or ""),
            data=payload.get("data") or {},
            ts=str(payload.get("ts") or utc_now()),
        )

    def to_sse(self) -> str:
        return (
            f"id: {self.seq}\nevent: {self.type}\n"
            f"data: {json.dumps(self.to_wire(), ensure_ascii=False)}\n\n"
        )


class EventBroker:
    """In-memory fan-out with replay-safe persistence behind it.

    Single-process by design. Multi-worker deployments should replace this
    with a Redis stream using the same `Event` wire format.
    """

    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        self.subscribers: list[asyncio.Queue[Event]] = []
        # Short in-memory buffer closes the gap between replaying persisted
        # events and subscribing to live fan-out.
        self.history: deque[Event] = deque(maxlen=2000)
        self.seq = 0
        self.done = False

    def _broadcast(self, event: Event) -> None:
        self.history.append(event)
        for queue in list(self.subscribers):
            queue.put_nowait(event)

    def emit(self, type_: str, data: dict[str, Any] | None = None) -> Event:
        if type_ not in EVENT_TYPES:
            raise ValueError(f"Unknown event type: {type_}")
        self.seq += 1
        event = Event(job_id=self.job_id, seq=self.seq, type=type_, data=data or {})
        self._broadcast(event)
        return event

    def finish(self) -> None:
        if self.done:
            return
        self.done = True
        self._broadcast(Event(job_id=self.job_id, seq=self.seq + 1, type="__end__"))

    async def stream(self, after_seq: int = 0) -> AsyncIterator[Event]:
        """Each subscriber owns its queue, so multiple tabs receive all events."""
        if self.done:
            # History is replayed from persistence by the SSE endpoint.
            return
        queue: asyncio.Queue[Event] = asyncio.Queue()
        # Subscribe before replaying the buffer so an event emitted in between
        # is queued rather than lost.
        self.subscribers.append(queue)
        last_yielded = after_seq
        try:
            for event in list(self.history):
                if event.type == "__end__" or event.seq <= after_seq:
                    continue
                last_yielded = max(last_yielded, event.seq)
                yield event
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield Event(job_id=self.job_id, seq=-1, type="heartbeat")
                    continue
                if event.type == "__end__":
                    return
                if event.seq > last_yielded:
                    last_yielded = event.seq
                    yield event
        finally:
            if queue in self.subscribers:
                self.subscribers.remove(queue)
