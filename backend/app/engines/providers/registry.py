"""Provider factory with declared defaults for every adapter type."""

from __future__ import annotations

from typing import Any

from app.core.errors import ValidationError
from app.engines.providers.base import BaseProvider
from app.engines.providers.local_model import LocalModelProvider
from app.engines.providers.local_tracer import LocalTracerProvider
from app.engines.providers.mock import MockProvider
from app.engines.providers.native_svg import NativeSvgProvider
from app.engines.providers.openai_compatible import OpenAICompatibleProvider

REGISTRY: dict[str, type[BaseProvider]] = {
    "local-tracer": LocalTracerProvider,
    "mock": MockProvider,
    "local-model": LocalModelProvider,
    "openai-compatible": OpenAICompatibleProvider,
    "native-svg": NativeSvgProvider,
}


def create_provider(config: dict[str, Any]) -> BaseProvider:
    type_ = config.get("type")
    if type_ == "custom-rest":
        # A custom REST adapter is an OpenAI-compatible transport with a
        # user-supplied message path; no frontend change is required.
        config = {**config, "type": "openai-compatible"}
        type_ = "openai-compatible"
    provider_class = REGISTRY.get(type_)
    if provider_class is None:
        raise ValidationError(f"Unknown provider type: {type_}")
    return provider_class(config)


def provider_types() -> list[str]:
    return sorted(REGISTRY)
