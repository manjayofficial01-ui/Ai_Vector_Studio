"""Replay engine: reconstruct genuine generation progression from stored events."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def build_replay(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    frames: list[dict[str, Any]] = []
    checkpoints: list[dict[str, Any]] = []
    offset = 0
    started_at: str | None = None
    ended_at: str | None = None

    ordered = sorted(events, key=lambda e: e.get("seq", 0))
    for event in ordered:
        type_ = event.get("type")
        if type_ == "job.started" and started_at is None:
            started_at = event.get("ts")
        if type_ in {"generation.completed", "generation.cancelled", "generation.failed"}:
            ended_at = event.get("ts")
        if type_ == "generation.delta":
            delta = event.get("data", {}).get("delta", "")
            offset += len(delta)
            frames.append(
                {
                    "seq": event.get("seq"),
                    "ts": event.get("ts"),
                    "offset": offset,
                    "delta": delta,
                    "take": event.get("data", {}).get("take", 1),
                }
            )
        elif type_ == "generation.checkpoint":
            checkpoints.append(
                {
                    "seq": event.get("seq"),
                    "ts": event.get("ts"),
                    "offset": event.get("data", {}).get("offset", offset),
                    "type": "checkpoint",
                }
            )

    return {
        "frames": frames,
        "checkpoints": checkpoints,
        "totalChars": offset,
        "startedAt": started_at,
        "endedAt": ended_at,
        "frameCount": len(frames),
    }
