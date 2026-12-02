"""Small, dependency-free identifier helpers."""

from __future__ import annotations

import re
import time
import uuid

_SAFE = re.compile(r"[^a-z0-9_-]+")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def safe_name(value: str, fallback: str = "item") -> str:
    cleaned = _SAFE.sub("-", value.strip().lower())
    return cleaned[:40] or fallback


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000
