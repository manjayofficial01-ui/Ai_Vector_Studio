"""Deterministic mock provider.

It emits genuine SVG vector primitives derived from the processed image palette.
It is NOT an AI model. It exists so the whole pipeline can be exercised and
tested without credentials. The UI labels it clearly as mock.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import AsyncIterator
from typing import Any

from PIL import Image

from app.engines.providers.base import (
    BaseProvider,
    GenerationChunk,
    GenerationRequest,
    normalize_usage,
)
from app.models.schemas import Capabilities, ProviderTestResult


def palette_from_image(path: Any) -> list[str]:
    with Image.open(path) as img:
        img = img.convert("RGB")
        img.thumbnail((32, 32))
        pixels = list(img.getdata())
    step = max(1, len(pixels) // 6)
    colors: list[str] = []
    for index in range(0, len(pixels), step):
        r, g, b = pixels[index]
        hex_color = f"#{r:02x}{g:02x}{b:02x}"
        if hex_color not in colors:
            colors.append(hex_color)
        if len(colors) >= 5:
            break
    while len(colors) < 5:
        colors.append(["#12212b", "#1f6f78", "#34d6b3", "#e7ede8", "#0b0d10"][len(colors)])
    return colors


def build_mock_svg(path: Any, seed: str) -> str:
    colors = palette_from_image(path)
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    a = 90 + digest[0] % 120
    b = 80 + digest[1] % 120
    c = 60 + digest[2] % 100
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" '
        'width="512" height="512" role="img" aria-label="mock reconstruction">\n'
        "  <defs>\n"
        '    <linearGradient id="mock-bg" x1="0" y1="0" x2="1" y2="1">\n'
        f'      <stop offset="0%" stop-color="{colors[0]}"/>\n'
        f'      <stop offset="100%" stop-color="{colors[1]}"/>\n'
        "    </linearGradient>\n"
        '    <radialGradient id="mock-glow" cx="50%" cy="45%" r="60%">\n'
        f'      <stop offset="0%" stop-color="{colors[2]}" stop-opacity="0.85"/>\n'
        f'      <stop offset="100%" stop-color="{colors[2]}" stop-opacity="0"/>\n'
        "    </radialGradient>\n"
        "  </defs>\n"
        '  <g id="background">\n'
        '    <rect x="0" y="0" width="512" height="512" fill="url(#mock-bg)"/>\n'
        "  </g>\n"
        '  <g id="subject">\n'
        f'    <ellipse cx="256" cy="248" rx="{a}" ry="{b}" '
        'fill="url(#mock-glow)"/>\n'
        f'    <circle cx="256" cy="248" r="{c}" fill="{colors[2]}" '
        f'stroke="{colors[3]}" stroke-width="4"/>\n'
        f'    <path d="M {256 - a} 400 L 256 {400 - b // 2} L {256 + a} 400 Z" '
        f'fill="{colors[3]}" fill-opacity="0.7"/>\n'
        "  </g>\n"
        '  <g id="details">\n'
        f'    <line x1="70" y1="70" x2="442" y2="70" stroke="{colors[3]}" '
        'stroke-width="3" stroke-linecap="round"/>\n'
        f'    <rect x="70" y="446" width="372" height="6" rx="3" fill="{colors[4]}"/>\n'
        "  </g>\n"
        "</svg>\n"
    )


class MockProvider(BaseProvider):
    type = "mock"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(
            image_input=True,
            streaming=True,
            context_window=32_000,
            max_output_tokens=30_000,
            temperature=True,
            continuation=True,
            native_svg=True,
            mock=True,
        )

    async def test_connection(self) -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            message="Mock provider ready (no network calls, deterministic output)",
            capabilities=self.capabilities(),
            latency_ms=1,
        )

    async def stream(self, request: GenerationRequest) -> AsyncIterator[GenerationChunk]:
        svg = build_mock_svg(request.image_path, str(request.image_path))
        chunk_size = 96
        for offset in range(0, len(svg), chunk_size):
            yield GenerationChunk(delta=svg[offset : offset + chunk_size], estimated=True)
        yield GenerationChunk(
            delta="",
            finish_reason="stop",
            usage=normalize_usage(
                {"prompt_tokens": 1024, "completion_tokens": len(svg) // 4, "total_tokens": 1024 + len(svg) // 4}
            ),
            estimated=True,
        )
