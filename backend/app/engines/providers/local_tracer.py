"""Built-in high-fidelity smooth cubic-Bezier local vectorizer provider."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from app.engines.providers.base import (
    BaseProvider,
    GenerationChunk,
    GenerationRequest,
    normalize_usage,
)
from app.engines.centerline import trace_centerline
from app.engines.tracer import trace_image_to_svg
from app.models.schemas import Capabilities, ProviderTestResult


class LocalTracerProvider(BaseProvider):
    type = "local-tracer"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(
            image_input=True,
            streaming=True,
            context_window=64_000,
            max_output_tokens=60_000,
            max_image_edge=2048,
            temperature=False,
            continuation=False,
            native_svg=False,
            mock=False,
        )

    async def test_connection(self) -> ProviderTestResult:
        return ProviderTestResult(
            ok=True,
            message="Local Precision Tracer ready (offline cubic-Bezier engine)",
            capabilities=self.capabilities(),
            latency_ms=1,
        )

    async def stream(self, request: GenerationRequest) -> AsyncIterator[GenerationChunk]:
        source = (
            request.original_image_path
            if request.original_image_path and request.original_image_path.exists()
            else request.image_path
        )
        tracer = trace_centerline if request.settings.trace_mode == "centerline" else trace_image_to_svg
        svg = await asyncio.to_thread(tracer, source, request.settings)
        chunk_size = 4096
        for offset in range(0, len(svg), chunk_size):
            yield GenerationChunk(delta=svg[offset : offset + chunk_size], estimated=True)
            await asyncio.sleep(0)
        yield GenerationChunk(
            delta="",
            finish_reason="stop",
            usage=normalize_usage(
                {
                    "prompt_tokens": 0,
                    "completion_tokens": max(1, len(svg) // 4),
                    "total_tokens": max(1, len(svg) // 4),
                }
            ),
            estimated=False,
        )
