"""Discover the model catalogue exposed by a provider base URL.

The settings form needs to turn "base URL + API key" into a list of usable
model identifiers. This module owns that probe so the HTTP call, the URL guard
and the parsing rules live in one place and can be tested without a network.

Security notes:

* The base URL goes through :func:`validate_provider_url`, so the same SSRF
  rules that protect generation also protect discovery.
* The credential is never returned, logged or echoed back. Upstream error text
  is scrubbed against the resolved key before it leaves the process.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from app.config import settings
from app.engines.providers.base import validate_provider_url
from app.engines.providers.openai_compatible import _error_message, _models_endpoint
from app.models.schemas import ModelDiscoveryResult, ModelOption

MAX_MODELS = 500
MIN_TIMEOUT = 5.0
MAX_TIMEOUT = 60.0

_CATALOGUE_KEYS = ("data", "models", "result", "items", "results")


def _scrub(text: str, secret: str | None) -> str:
    """Remove a credential from any text that is about to reach the browser."""
    if not secret:
        return text
    return text.replace(secret, "***")


def _catalogue_entries(payload: Any) -> list[Any]:
    """Accept the shapes seen in the wild: OpenAI `data`, plain lists, wrappers."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in _CATALOGUE_KEYS:
            value = payload.get(key)
            if isinstance(value, list):
                return value
    return []


def _as_option(entry: Any) -> ModelOption | None:
    if isinstance(entry, str):
        identifier = entry.strip()
        return ModelOption(id=identifier) if identifier else None
    if not isinstance(entry, dict):
        return None

    identifier = entry.get("id") or entry.get("model") or entry.get("name")
    if not isinstance(identifier, str) or not identifier.strip():
        return None
    identifier = identifier.strip()

    display = entry.get("display_name") or entry.get("displayName")
    if not isinstance(display, str) or not display.strip() or display.strip() == identifier:
        display = None

    modality = entry.get("modality") or entry.get("model_type")
    if not isinstance(modality, str) or not modality.strip():
        modality = None

    owner = entry.get("owned_by") or entry.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        owner = None

    return ModelOption(
        id=identifier,
        display_name=display.strip() if display else None,
        modality=modality.strip() if modality else None,
        owned_by=owner.strip() if owner else None,
    )


def _resolve_key(api_key: str | None, api_key_env: str | None) -> str | None:
    if api_key:
        return api_key
    if api_key_env:
        return os.getenv(api_key_env) or None
    return None


async def discover_models(
    data: dict[str, Any], stored_key: str | None = None, stored_key_env: str | None = None
) -> ModelDiscoveryResult:
    """Return the model identifiers a provider base URL advertises."""
    provider_type = data.get("type") or "openai-compatible"
    if provider_type in {"mock", "local-tracer"}:
        return ModelDiscoveryResult(
            ok=True,
            models=[],
            message="Built-in local providers are deterministic and expose no model catalogue.",
        )

    # Raises ValidationError (HTTP 400) for unsafe or malformed URLs. The
    # local-model type is loopback-only by design, so loopback is always
    # permitted for it regardless of the global ALLOW_LOCAL_PROVIDERS gate.
    allow_local = settings.allow_local_providers or provider_type == "local-model"
    base = validate_provider_url(data.get("base_url"), allow_local)

    secret = _resolve_key(data.get("api_key"), data.get("api_key_env")) or _resolve_key(
        stored_key, stored_key_env
    )

    requested = data.get("timeout_seconds") or settings.provider_timeout_seconds
    try:
        timeout = float(requested)
    except (TypeError, ValueError):
        timeout = float(settings.provider_timeout_seconds)
    timeout = min(max(timeout, MIN_TIMEOUT), MAX_TIMEOUT)

    headers = {"Accept": "application/json"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"

    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(_models_endpoint(base), headers=headers)
    except httpx.HTTPError as exc:
        return ModelDiscoveryResult(
            ok=False,
            message=f"Connection failed: {exc.__class__.__name__}",
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    elapsed = int((time.monotonic() - started) * 1000)

    if response.status_code >= 400:
        detail = _scrub(_error_message(response.text), secret)
        return ModelDiscoveryResult(
            ok=False,
            message=f"Model catalogue returned HTTP {response.status_code}: {detail}",
            latency_ms=elapsed,
        )

    try:
        payload = response.json()
    except ValueError:
        return ModelDiscoveryResult(
            ok=False,
            message="Model catalogue was not valid JSON",
            latency_ms=elapsed,
        )

    options: list[ModelOption] = []
    seen: set[str] = set()
    for entry in _catalogue_entries(payload):
        option = _as_option(entry)
        if option is None or option.id in seen:
            continue
        seen.add(option.id)
        options.append(option)
        if len(options) >= MAX_MODELS:
            break

    if not options:
        return ModelDiscoveryResult(
            ok=False,
            message=(
                "This endpoint listed no models. Type the identifier manually, "
                "or check that the base URL points at the API root."
            ),
            latency_ms=elapsed,
        )

    options.sort(key=lambda option: option.id.lower())
    return ModelDiscoveryResult(
        ok=True,
        models=options,
        message=f"{len(options)} models available",
        latency_ms=elapsed,
    )
