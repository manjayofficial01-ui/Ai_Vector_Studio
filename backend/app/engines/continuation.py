"""Continuation and recovery engine with bounded, validated merges."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.engines.synthesis import extract_svg
from app.models.schemas import Capabilities, GenerationSettings

CONTINUE_INSTRUCTION = (
    "Continue the SVG exactly where it stopped. Output only the remaining SVG "
    "content, preserving the same coordinate system, identifiers and definitions. "
    "Do not repeat any already-generated content."
)


@dataclass
class ContinuationDecision:
    action: str  # done | continue | incomplete | blocked
    reason: str
    suffix_prompt: str | None = None


def decide_continuation(
    raw: str,
    finish_reason: str | None,
    capabilities: Capabilities,
    settings: GenerationSettings,
    take: int,
    budget: int,
    cost_guard: bool = False,
) -> ContinuationDecision:
    if extract_svg(raw):
        return ContinuationDecision("done", "complete-svg-root")
    if take >= budget:
        return ContinuationDecision("incomplete", "take-budget-reached")
    if cost_guard:
        return ContinuationDecision("incomplete", "cost-or-time-budget-reached")
    if not capabilities.continuation:
        return ContinuationDecision(
            "blocked", "provider-does-not-support-continuation"
        )
    if finish_reason in {"length", "max_tokens"}:
        reason = "output-token-limit"
    elif finish_reason == "content_filter":
        return ContinuationDecision("incomplete", "content-filter")
    elif finish_reason in {None, "stop"}:
        reason = "early-stop"
    else:
        reason = f"stop-reason-{finish_reason}"

    tail = raw[-2400:] if len(raw) > 2400 else raw
    return ContinuationDecision(
        "continue",
        reason,
        f"{tail}\n\n{CONTINUE_INSTRUCTION}",
    )


def safe_merge(base: str, suffix: str) -> str:
    """Merge a continuation without duplicating overlap or roots."""
    if not suffix:
        return base
    if re.search(r"<svg\b", suffix, re.IGNORECASE):
        raise ValueError("Continuation contains a second SVG root; merge rejected")
    if "</svg" in suffix.lower():
        cleaned = suffix
    else:
        cleaned = suffix

    # Detect a repeated overlap: longest suffix of base that is a prefix of suffix.
    max_len = min(600, len(base), len(cleaned))
    overlap = 0
    for length in range(max_len, 0, -1):
        if base[-length:] == cleaned[:length]:
            overlap = length
            break
    if overlap:
        cleaned = cleaned[overlap:]
    if not cleaned:
        return base
    return base + cleaned
