"""OpenAI-compatible multimodal chat-completions adapter with real streaming."""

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


def _endpoint(base_url: str, extra: dict[str, Any]) -> str:
    configured = extra.get("chat_path")
    if configured:
        return f"{base_url}/{str(configured).lstrip('/')}"
    if base_url.endswith("/chat/completions"):
        return base_url
    if base_url.endswith("/v1"):
        return f"{base_url}/chat/completions"
    return f"{base_url}/v1/chat/completions"


def _models_endpoint(base_url: str) -> str:
    if base_url.endswith("/models"):
        return base_url
    if base_url.endswith("/v1"):
        return f"{base_url}/models"
    return f"{base_url}/v1/models"


def _error_message(body: str) -> str:
    text = body.strip()
    if not text:
        return "empty error response"
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return text[:300]
    if isinstance(parsed, dict):
        error = parsed.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or error)[:300]
        if error:
            return str(error)[:300]
        if parsed.get("message"):
            return str(parsed["message"])[:300]
    return text[:300]


def _catalog_model(payload: dict[str, Any], model_id: str) -> dict[str, Any] | None:
    for item in payload.get("data") or []:
        if isinstance(item, dict) and item.get("id") == model_id:
            return item
    return None


def _merged_capabilities(base: Capabilities, model: dict[str, Any] | None) -> Capabilities:
    if not model:
        return base
    updates: dict[str, Any] = {}
    declared = model.get("capabilities") or {}
    if isinstance(declared, dict) and "vision" in declared:
        updates["image_input"] = bool(declared["vision"])
    if model.get("context_length"):
        updates["context_window"] = int(model["context_length"])
    if model.get("max_output_tokens"):
        updates["max_output_tokens"] = int(model["max_output_tokens"])
    return base.model_copy(update=updates) if updates else base


class OpenAICompatibleProvider(BaseProvider):
    type = "openai-compatible"

    def default_capabilities(self) -> Capabilities:
        return Capabilities(
            image_input=True,
            streaming=True,
            context_window=32_000,
            max_output_tokens=30_000,
            temperature=True,
            assistant_prefill=False,
            continuation=False,
            structured_output=False,
        )

    def build_payload(self, request: GenerationRequest) -> dict[str, Any]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": request.system_prompt},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": read_image_data_url(request.image_path)},
                    },
                    {"type": "text", "text": request.user_prompt},
                ],
            },
        ]
        if request.continuation:
            messages.append(
                {
                    "role": "assistant",
                    "content": request.continuation,
                }
            )
            messages.append(
                {
                    "role": "user",
                    "content": "Continue the SVG exactly where it stopped. Output only the remaining SVG content.",
                }
            )
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "stream": True,
            # Some OpenAI-compatible gateways, including xKiro, only emit a
            # usage frame when it is explicitly requested.
            "stream_options": {"include_usage": True},
        }
        if "extra_body" in self.extra and isinstance(self.extra["extra_body"], dict):
            payload.update(self.extra["extra_body"])
        return payload

    async def test_connection(self) -> ProviderTestResult:
        import time

        base = self.validate_url()
        capabilities = self.capabilities()
        if not self.resolved_api_key():
            detail = (
                f"API key environment variable {self.api_key_env} is not set"
                if self.api_key_env
                else "An API key is required"
            )
            return ProviderTestResult(ok=False, message=detail, capabilities=capabilities)

        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                catalog = await client.get(_models_endpoint(base), headers=self.auth_headers())
                model: dict[str, Any] | None = None
                if catalog.status_code < 400:
                    try:
                        model = _catalog_model(catalog.json(), self.model_id)
                    except ValueError:
                        model = None
                    capabilities = _merged_capabilities(capabilities, model)

                if model and model.get("modality") not in (None, "chat"):
                    modality = model.get("modality", "non-chat")
                    return ProviderTestResult(
                        ok=False,
                        message=(
                            f"Model {self.model_id} is an {modality} model. "
                            "Select a chat-completions model for SVG generation."
                        ),
                        capabilities=capabilities,
                    )

                probe: dict[str, Any] = {
                    "model": self.model_id,
                    "messages": [{"role": "user", "content": "Reply with OK."}],
                    "max_tokens": 32,
                    "stream": False,
                }
                extra_body = self.extra.get("extra_body")
                if isinstance(extra_body, dict):
                    for field in ("reasoning_effort",):
                        if field in extra_body:
                            probe[field] = extra_body[field]
                response = await client.post(
                    _endpoint(base, self.extra), json=probe, headers=self.auth_headers()
                )
            if response.status_code >= 400:
                return ProviderTestResult(
                    ok=False,
                    message=(
                        f"Model probe returned HTTP {response.status_code}: "
                        f"{_error_message(response.text)}"
                    ),
                    capabilities=capabilities,
                )
        except httpx.HTTPError as exc:
            return ProviderTestResult(
                ok=False, message=f"Connection failed: {exc.__class__.__name__}"
            )
        return ProviderTestResult(
            ok=True,
            message=f"Connected to {self.model_id or 'model'} (chat probe OK)",
            capabilities=capabilities,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    async def stream(self, request: GenerationRequest) -> AsyncIterator[GenerationChunk]:
        base = self.validate_url()
        endpoint = _endpoint(base, self.extra)
        payload = self.build_payload(request)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST", endpoint, json=payload, headers=self.auth_headers()
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", "replace")
                        raise provider_error(
                            f"Provider returned HTTP {response.status_code}", body
                        )
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw in {"", "[DONE]"}:
                            continue
                        try:
                            event = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        # xKiro reports upstream failures inside an already-open
                        # 200 stream. Without this check the UI simply stops.
                        if "error" in event:
                            error = event.get("error")
                            message = (
                                error.get("message")
                                if isinstance(error, dict)
                                else str(error)
                            ) or "Unknown provider stream error"
                            raise provider_error("Provider stream error", str(message))
                        usage = normalize_usage(event.get("usage"))
                        choices = event.get("choices") or []
                        if not choices:
                            if usage:
                                yield GenerationChunk(usage=usage, estimated=False)
                            continue
                        choice = choices[0]
                        delta = (choice.get("delta") or {}).get("content") or ""
                        finish = choice.get("finish_reason")
                        yield GenerationChunk(
                            delta=delta,
                            usage=usage,
                            finish_reason=finish,
                            estimated=usage is None,
                        )
        except httpx.HTTPError as exc:
            raise provider_error("Provider request failed", str(exc)) from exc
