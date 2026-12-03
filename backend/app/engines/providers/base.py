"""Provider abstraction. Model-specific code never leaves this package."""

from __future__ import annotations

import ipaddress
import os
import socket
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.config import settings
from app.core.errors import ProviderError, ValidationError
from app.models.schemas import Capabilities, GenerationSettings, ProviderTestResult, TransformMetadata


@dataclass
class GenerationChunk:
    delta: str = ""
    usage: dict[str, Any] | None = None
    finish_reason: str | None = None
    estimated: bool = True


@dataclass
class GenerationRequest:
    image_path: Path
    metadata: TransformMetadata
    system_prompt: str
    user_prompt: str
    settings: GenerationSettings
    max_output_tokens: int = 30_000
    temperature: float = 0.0
    continuation: str | None = None
    seed: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    original_image_path: Path | None = None


class BaseProvider(ABC):
    type: str = "base"

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.model_id = config.get("model_id", "")
        self.base_url = config.get("base_url")
        self.api_key = config.get("api_key")
        self.api_key_env = config.get("api_key_env")
        self.timeout = float(config.get("timeout_seconds") or settings.provider_timeout_seconds)
        self.extra = config.get("extra") or {}

    def capabilities(self) -> Capabilities:
        declared = self.config.get("capabilities") or {}
        if hasattr(declared, "model_dump"):
            declared = declared.model_dump()
        return Capabilities(**{**self.default_capabilities().model_dump(), **declared})

    @abstractmethod
    def default_capabilities(self) -> Capabilities:
        raise NotImplementedError

    @abstractmethod
    async def test_connection(self) -> ProviderTestResult:
        raise NotImplementedError

    @abstractmethod
    async def stream(self, request: GenerationRequest) -> Any:
        """Async iterator of GenerationChunk."""
        raise NotImplementedError

    def validate_url(self) -> str:
        return validate_provider_url(self.base_url, settings.allow_local_providers)

    def resolved_api_key(self) -> str | None:
        """Resolve a server-side environment reference without exposing it."""
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.getenv(str(self.api_key_env)) or None
        return None

    def auth_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self.resolved_api_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers


def validate_provider_url(url: str | None, allow_local: bool = False) -> str:
    """SSRF guard: format, credentials, scheme and address checks."""
    if not url or not isinstance(url, str):
        raise ValidationError("A provider base URL is required")
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValidationError("Provider URL must use http or https")
    if parsed.username or parsed.password:
        raise ValidationError("Provider URL must not contain credentials")
    host = parsed.hostname
    if not host:
        raise ValidationError("Provider URL has no host")

    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    try:
        addresses.append(ipaddress.ip_address(host))
    except ValueError:
        try:
            # Enumerate every A/AAAA record, not just the first one.
            for result in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM):
                try:
                    address = ipaddress.ip_address(result[4][0])
                except ValueError:
                    continue
                if address not in addresses:
                    addresses.append(address)
        except (socket.gaierror, ValueError) as exc:
            raise ValidationError("Provider host could not be resolved", {"host": host}) from exc
    if not addresses:
        raise ValidationError("Provider host resolved to no usable address", {"host": host})

    cgnat = ipaddress.ip_network("100.64.0.0/10")
    is_local = any(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or (isinstance(addr, ipaddress.IPv4Address) and addr in cgnat)
        for addr in addresses
    )
    if is_local and not allow_local:
        raise ValidationError(
            "Private or loopback provider addresses are disabled. "
            "Set ALLOW_LOCAL_PROVIDERS=true for self-hosted inference.",
            {"host": host},
        )
    if not is_local and parsed.scheme != "https":
        raise ValidationError("Remote providers must use https")
    return url.strip().rstrip("/")


def read_image_data_url(path: Path) -> str:
    import base64

    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return "data:image/png;base64," + payload


def normalize_usage(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    if not raw:
        return None
    return {
        "promptTokens": raw.get("prompt_tokens") or raw.get("input_tokens"),
        "completionTokens": raw.get("completion_tokens") or raw.get("output_tokens"),
        "totalTokens": raw.get("total_tokens"),
        "estimated": False,
    }


def provider_error(message: str, detail: str = "") -> ProviderError:
    return ProviderError(message, {"detail": detail[:400]})
