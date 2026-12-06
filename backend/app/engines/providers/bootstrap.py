"""Optional server-side provider bootstrap from environment configuration.

This keeps the credential on the server: provider rows reference an environment
variable instead of copying the secret into SQLite or the browser.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import is_hosted, settings
from app.db import repository as repo
from app.engines.providers.base import validate_provider_url
from app.models.schemas import Capabilities

logger = logging.getLogger(__name__)

API_KEY_ENV = "XKIRO_API_KEY"

DISPLAY_NAMES = {
    "qwen/qwen3.8-omni-flash:free": "xKiro · Qwen3.8 Omni Flash (free)",
    "qwen/qwen3.8-max:free": "xKiro · Qwen3.8 Max (free)",
    "sensenova/sensenova-6.8-flash-lite": "xKiro · SenseNova 6.8 Flash-Lite",
}

# These are live catalog facts observed on 2026-12-02. Explicitly disabling
# reasoning avoids multi-second thinking delays before the first SVG token.
REASONING_EFFORT = {
    "qwen/qwen3.8-omni-flash:free": "off",
    "qwen/qwen3.8-max:free": "off",
    "sensenova/sensenova-6.8-flash-lite": "none",
}


def _display_name(model_id: str, info: dict[str, Any] | None) -> str:
    if model_id in DISPLAY_NAMES:
        return DISPLAY_NAMES[model_id]
    if info and info.get("display_name"):
        return f"xKiro · {info['display_name']}"
    return f"xKiro · {model_id}"


def _capabilities(info: dict[str, Any] | None) -> Capabilities:
    capabilities = Capabilities(
        image_input=True,
        streaming=True,
        context_window=32_000,
        max_output_tokens=30_000,
        max_image_edge=2048,
        temperature=True,
        continuation=False,
        structured_output=False,
        seed=False,
    )
    if not info:
        return capabilities
    updates: dict[str, Any] = {}
    declared = info.get("capabilities") or {}
    if isinstance(declared, dict) and "vision" in declared:
        updates["image_input"] = bool(declared["vision"])
    if info.get("context_length"):
        updates["context_window"] = int(info["context_length"])
    if info.get("max_output_tokens"):
        updates["max_output_tokens"] = int(info["max_output_tokens"])
    return capabilities.model_copy(update=updates)


def _extra(model_id: str, info: dict[str, Any] | None) -> dict[str, Any]:
    extra: dict[str, Any] = {"source": "xkiro-env-bootstrap"}
    effort = REASONING_EFFORT.get(model_id)
    if effort:
        extra["extra_body"] = {"reasoning_effort": effort}
    if info:
        extra["catalog"] = {
            "display_name": info.get("display_name"),
            "access_tier": info.get("access_tier"),
            "modality": info.get("modality"),
        }
    return extra


async def _fetch_catalog(base_url: str) -> dict[str, dict[str, Any]]:
    timeout = min(float(settings.provider_timeout_seconds), 10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{base_url}/models")
        if response.status_code >= 400:
            logger.warning("xKiro catalog returned HTTP %s", response.status_code)
            return {}
        payload = response.json()
        items = payload.get("data") or []
        return {
            item["id"]: item
            for item in items
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("xKiro catalog unavailable during bootstrap: %s", type(exc).__name__)
        return {}


async def bootstrap_builtin_providers() -> None:
    """Ensure the built-in offline cubic-Bezier tracer exists and upgrade stale VLM profiles."""
    existing = await repo.list_providers()
    if not any(provider.type == "local-tracer" for provider in existing):
        from app.engines.providers.local_tracer import LocalTracerProvider

        caps = LocalTracerProvider({}).capabilities().model_dump(mode="json")
        await repo.create_provider(
            {
                "name": "Local Precision Tracer (built-in)",
                "type": "local-tracer",
                "base_url": None,
                "model_id": "cubic-bezier-v1",
                "api_key": None,
                "api_key_env": None,
                "timeout_seconds": 60.0,
                "preprocessing_profile": "aspect",
                "capabilities": caps,
                "extra": {"source": "builtin-tracer"},
            }
        )
        logger.info("Bootstrapped built-in Local Precision Tracer provider")

    # The public web workspace defaults to an OpenAI-compatible provider. The
    # built-in tracer stays available as a no-key fallback in the model picker.
    if is_hosted() and not any(p.type == "openai-compatible" for p in existing):
        from app.engines.providers.openai_compatible import OpenAICompatibleProvider

        caps = OpenAICompatibleProvider({}).capabilities().model_dump(mode="json")
        await repo.create_provider(
            {
                "name": "OpenAI-compatible (add your API key in Settings)",
                "type": "openai-compatible",
                "base_url": "https://api.openai.com/v1",
                "model_id": "gpt-4o-mini",
                "api_key": None,
                "api_key_env": None,
                "timeout_seconds": float(settings.provider_timeout_seconds),
                "preprocessing_profile": "aspect",
                "capabilities": caps,
                "extra": {"source": "web-demo-default"},
            }
        )
        logger.info("Bootstrapped OpenAI-compatible web provider")

    # xKiro chat VLMs previously defaulted to 2048² gray-127 square padding, which
    # distorted non-square viewBoxes; upgrade bootstrapped rows to aspect-fit.
    for provider in existing:
        if (
            provider.type == "openai-compatible"
            and provider.preprocessing_profile == "reference"
            and (provider.extra or {}).get("source") == "xkiro-env-bootstrap"
        ):
            await repo.update_provider(provider.id, {"preprocessing_profile": "aspect"})
            logger.info("Upgraded %s preprocessing_profile to aspect", provider.model_id)


async def bootstrap_xkiro_providers() -> None:
    """Seed configured xKiro chat models once, if not already present."""
    if not settings.xkiro_base_url or not settings.xkiro_api_key:
        return
    model_ids = settings.xkiro_models
    if not model_ids:
        return

    try:
        base_url = validate_provider_url(
            settings.xkiro_base_url, settings.allow_local_providers
        )
    except Exception as exc:
        logger.warning("xKiro bootstrap skipped: %s", exc)
        return

    catalog = await _fetch_catalog(base_url)
    existing = await repo.list_providers()
    known = {(provider.base_url, provider.model_id) for provider in existing}

    for model_id in model_ids:
        info = catalog.get(model_id)
        if catalog and info is None:
            logger.warning("xKiro model %s is not in the live catalog; skipped", model_id)
            continue
        if info and info.get("modality") not in (None, "chat"):
            logger.warning(
                "xKiro model %s is a %s model; skipped for chat generation",
                model_id,
                info.get("modality", "non-chat"),
            )
            continue
        if (base_url, model_id) in known:
            continue

        await repo.create_provider(
            {
                "name": _display_name(model_id, info),
                "type": "openai-compatible",
                "base_url": base_url,
                "model_id": model_id,
                "api_key": None,
                "api_key_env": API_KEY_ENV,
                "timeout_seconds": float(settings.provider_timeout_seconds),
                "preprocessing_profile": "aspect",
                "capabilities": _capabilities(info).model_dump(mode="json"),
                "extra": _extra(model_id, info),
            }
        )
        logger.info("Bootstrapped xKiro provider for %s", model_id)
