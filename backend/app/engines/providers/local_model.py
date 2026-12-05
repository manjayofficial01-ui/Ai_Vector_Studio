"""Local AI provider: an OpenAI-compatible server on loopback, no API key.

The adapter deliberately permits only loopback hosts. A user who wants a
remote OpenAI-compatible endpoint should use the normal provider type, which
keeps the SSRF guard and credential policy intact.
"""

from __future__ import annotations

import time
from urllib.parse import urlparse

import httpx

from app.core.errors import ValidationError
from app.engines.providers.base import validate_provider_url
from app.engines.providers.openai_compatible import (
    OpenAICompatibleProvider,
    _endpoint,
    _models_endpoint,
)
from app.models.schemas import Capabilities, ProviderTestResult


class LocalModelProvider(OpenAICompatibleProvider):
    type = "local-model"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(
            image_input=True,
            streaming=True,
            context_window=32_000,
            max_output_tokens=30_000,
            temperature=True,
            assistant_prefill=False,
            continuation=True,
            structured_output=False,
        )

    def validate_url(self) -> str:
        host = (urlparse(self.base_url or "").hostname or "").lower()
        if host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValidationError(
                "Local model endpoints must use loopback (127.0.0.1, ::1 or localhost)"
            )
        return validate_provider_url(self.base_url, True)

    async def test_connection(self) -> ProviderTestResult:
        started = time.monotonic()
        capabilities = self.capabilities()
        try:
            base = self.validate_url()
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                catalog = await client.get(_models_endpoint(base), headers=self.auth_headers())
                if catalog.status_code >= 400:
                    return ProviderTestResult(
                        ok=False,
                        message=f"Local runtime returned HTTP {catalog.status_code}",
                        capabilities=capabilities,
                    )
                probe = await client.post(
                    _endpoint(base, self.extra),
                    headers=self.auth_headers(),
                    json={
                        "model": self.model_id,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "max_tokens": 8,
                        "stream": False,
                    },
                )
                if probe.status_code >= 400:
                    return ProviderTestResult(
                        ok=False,
                        message=f"Local chat probe returned HTTP {probe.status_code}",
                        capabilities=capabilities,
                    )
        except Exception as exc:
            return ProviderTestResult(ok=False, message=str(exc)[:300], capabilities=capabilities)
        return ProviderTestResult(
            ok=True,
            message="Local model runtime reachable",
            capabilities=capabilities,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
