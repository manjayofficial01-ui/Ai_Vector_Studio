"""Normalize raw model text into a candidate SVG document."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.engines.svg_security import strip_markdown

SVG_PATTERN = re.compile(r"<svg\b[^>]*>.*?</svg\s*>", re.IGNORECASE | re.DOTALL)
SVG_SELF_CLOSING = re.compile(r"<svg\b[^>]*/>", re.IGNORECASE | re.DOTALL)


@dataclass
class SynthesisResult:
    status: str  # complete | partial | empty
    svg: str | None
    raw: str
    issues: list[str] = field(default_factory=list)


def extract_svg(raw: str) -> str | None:
    text = strip_markdown(raw)
    match = SVG_PATTERN.search(text)
    if match:
        return match.group(0)
    self_closing = SVG_SELF_CLOSING.search(text)
    return self_closing.group(0) if self_closing else None


def synthesize(raw: str) -> SynthesisResult:
    text = strip_markdown(raw)
    if not text:
        return SynthesisResult("empty", None, raw, ["No generation output"])
    svg = extract_svg(text)
    if svg:
        return SynthesisResult("complete", svg, raw, [])
    if re.search(r"<svg\b", text, re.IGNORECASE):
        start = re.search(r"<svg\b", text, re.IGNORECASE).start()
        return SynthesisResult(
            "partial", text[start:], raw, ["SVG root started but no closing tag was received"]
        )
    return SynthesisResult("partial", "", raw, ["No SVG root element found in output"])
