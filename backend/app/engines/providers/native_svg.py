"""Reference adapter for native image-to-SVG endpoints using the minimal `<image> SVG:` prompt.

This adapter does not impose an instruction-following format on specialized models.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.engines.providers.base import (
    BaseProvider,
    GenerationChunk,
    GenerationRequest,
    normalize_usage,
    provider_error,
    read_image_data_url,
)
from app.models.schemas import Capabilities, ProviderTestResult


class NativeSvgProvider(BaseProvider):
    type = "native-svg"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(
            image_input=True,
            streaming=True,
            context_window=32_768,
            max_output_tokens=30_000,
            max_image_edge=2048,
            temperature=True,
            assistant_prefill=True,
            continuation=False,
            native_svg=True,
            seed=False,
        )

    def build_payload(self, request: GenerationRequest) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model_id or "Unlimited-SVG",
            "image": read_image_data_url(request.image_path),
            "prompt": "<image> SVG:",
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "stream": True,
        }
        if self.extra.get("extra_body"):
            payload.update(self.extra["extra_body"])
        return payload

    async def test_connection(self) -> ProviderTestResult:
        base = self.validate_url()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{base}/health")
            return ProviderTestResult(
                ok=response.status_code < 400,
                message=f"Native endpoint HTTP {response.status_code}",
                capabilities=self.capabilities(),
            )
        except httpx.HTTPError as exc:
            return ProviderTestResult(ok=False, message=f"Connection failed: {exc.__class__.__name__}")

    async def stream(self, request: GenerationRequest) -> AsyncIterator[GenerationChunk]:
        base = self.validate_url()
        path = str(self.extra.get("generate_path", "/generate")).lstrip("/")
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST",
                    f"{base}/{path}",
                    json=self.build_payload(request),
                    headers=self.auth_headers(),
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", "replace")
                        raise provider_error(
                            f"Native provider returned HTTP {response.status_code}", body
                        )
                    async for line in response.aiter_lines():
                        if line.startswith("data:"):
                            raw = line[5:].strip()
                        else:
                            raw = line.strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            parsed = json.loads(raw)
                            delta = parsed.get("delta") or parsed.get("text") or ""
                            usage = normalize_usage(parsed.get("usage"))
                            finish = parsed.get("finish_reason")
                        except json.JSONDecodeError:
                            delta, usage, finish = raw, None, None
                        if delta:
                            yield GenerationChunk(delta=delta, usage=usage, finish_reason=finish)
        except httpx.HTTPError as exc:
            raise provider_error("Native provider request failed", str(exc)) from exc
