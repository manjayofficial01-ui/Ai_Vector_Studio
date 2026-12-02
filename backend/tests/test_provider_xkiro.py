from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import ProviderError
from app.engines.providers import bootstrap as bootstrap_module
from app.engines.providers.base import GenerationChunk, GenerationRequest
from app.engines.providers.openai_compatible import OpenAICompatibleProvider
from app.models.schemas import Capabilities, GenerationSettings, TransformMetadata
from tests.conftest import png_bytes

MODEL = "qwen/qwen3.8-omni-flash:free"
BASE_URL = "https://api.xkiro.com/v1"
DUMMY_KEY = "test-key-not-a-real-credential"


def _request(path: Path) -> GenerationRequest:
    return GenerationRequest(
        image_path=path,
        metadata=TransformMetadata(
            profile="reference",
            original_width=64,
            original_height=32,
            processed_width=64,
            processed_height=32,
            scale=1.0,
            offset_x=0,
            offset_y=0,
            feature_width=64,
            feature_height=32,
            orientation="normal",
            alpha_handling="flattened",
            padding=[127, 127, 127],
        ),
        system_prompt="Return SVG",
        user_prompt="Reconstruct the image",
        settings=GenerationSettings(),
        max_output_tokens=1024,
        temperature=0,
    )


def _provider(model_id: str = MODEL, **extra: Any) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        {
            "type": "openai-compatible",
            "name": "probe",
            "base_url": BASE_URL,
            "model_id": model_id,
            "api_key": DUMMY_KEY,
            "capabilities": Capabilities(
                image_input=True,
                streaming=True,
                context_window=100_000,
                max_output_tokens=65_536,
            ),
            "extra": extra,
        }
    )


class _FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        body: dict[str, Any] | None = None,
        lines: list[str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._body = body or {}
        if lines is not None:
            self._body["lines"] = lines
        self.text = str(self._body)

    def json(self) -> dict[str, Any]:
        return self._body

    async def aread(self) -> bytes:
        return self.text.encode()

    async def aiter_lines(self):
        for line in self._body.get("lines", []):
            yield line


class _FakeStream:
    def __init__(self, response: _FakeResponse) -> None:
        self.response = response

    async def __aenter__(self) -> _FakeResponse:
        return self.response

    async def __aexit__(self, *_: object) -> None:
        return None


class _FakeClient:
    def __init__(
        self,
        *,
        get: _FakeResponse | None = None,
        post: _FakeResponse | None = None,
        stream: _FakeResponse | None = None,
    ) -> None:
        self._get = get or _FakeResponse()
        self._post = post or _FakeResponse()
        self._stream = stream or _FakeResponse()
        self.post_calls: list[dict[str, Any]] = []
        self.stream_calls: list[dict[str, Any]] = []

    async def __aenter__(self) -> "_FakeClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get(self, *_: object, **__: object) -> _FakeResponse:
        return self._get

    async def post(self, _: str, **kwargs: Any) -> _FakeResponse:
        self.post_calls.append(kwargs)
        return self._post

    def stream(self, method: str, endpoint: str, **kwargs: Any) -> _FakeStream:
        self.stream_calls.append({"method": method, "endpoint": endpoint, **kwargs})
        return _FakeStream(self._stream)


def test_payload_requests_streaming_usage(tmp_path: Path) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(png_bytes())
    payload = _provider().build_payload(_request(image))
    assert payload["stream"] is True
    assert payload["stream_options"] == {"include_usage": True}


def test_mid_stream_error_is_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(png_bytes())
    stream = _FakeResponse(
        lines=[
            'data: {"choices":[{"delta":{"content":"<svg>"}}]}',
            'data: {"error":{"message":"temporarily at capacity","code":"service_unavailable"}}',
            "data: [DONE]",
        ]
    )
    monkeypatch.setattr(
        "app.engines.providers.openai_compatible.httpx.AsyncClient",
        lambda **_: _FakeClient(stream=stream),
    )

    async def run() -> list[GenerationChunk]:
        chunks: list[GenerationChunk] = []
        async for chunk in _provider().stream(_request(image)):
            chunks.append(chunk)
        return chunks

    with pytest.raises(ProviderError) as exc_info:
        asyncio.run(run())
    assert "temporarily at capacity" in exc_info.value.details["detail"]


def test_usage_frame_with_empty_choices_is_consumed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(png_bytes())
    stream = _FakeResponse(
        lines=[
            'data: {"choices":[{"delta":{"content":"x"}}]}',
            'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2,"total_tokens":12}}',
            "data: [DONE]",
        ]
    )
    monkeypatch.setattr(
        "app.engines.providers.openai_compatible.httpx.AsyncClient",
        lambda **_: _FakeClient(stream=stream),
    )

    async def run() -> list[GenerationChunk]:
        return [chunk async for chunk in _provider().stream(_request(image))]

    chunks = asyncio.run(run())
    assert "".join(chunk.delta for chunk in chunks) == "x"
    assert chunks[-1].usage == {
        "promptTokens": 10,
        "completionTokens": 2,
        "totalTokens": 12,
        "estimated": False,
    }


def test_connection_rejects_image_model(monkeypatch: pytest.MonkeyPatch) -> None:
    catalog = _FakeResponse(
        body={
            "data": [
                {
                    "id": "sensenova/sensenova-u1.5-lite",
                    "modality": "image",
                    "capabilities": {"vision": False},
                }
            ]
        }
    )
    client = _FakeClient(get=catalog)
    monkeypatch.setattr(
        "app.engines.providers.openai_compatible.httpx.AsyncClient",
        lambda **_: client,
    )
    provider = _provider("sensenova/sensenova-u1.5-lite")
    result = asyncio.run(provider.test_connection())
    assert result.ok is False
    assert "image" in result.message.lower()
    assert client.post_calls == []


def test_connection_probes_model_with_env_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XKIRO_TEST_KEY", DUMMY_KEY)
    catalog = _FakeResponse(
        body={
            "data": [
                {
                    "id": MODEL,
                    "modality": "chat",
                    "context_length": 1_000_000,
                    "max_output_tokens": 65_536,
                    "capabilities": {"vision": True},
                }
            ]
        }
    )
    client = _FakeClient(get=catalog, post=_FakeResponse(body={"choices": []}))
    monkeypatch.setattr(
        "app.engines.providers.openai_compatible.httpx.AsyncClient",
        lambda **_: client,
    )
    provider = OpenAICompatibleProvider(
        {
            "name": "env-key",
            "type": "openai-compatible",
            "base_url": BASE_URL,
            "model_id": MODEL,
            "api_key_env": "XKIRO_TEST_KEY",
            "extra": {"extra_body": {"reasoning_effort": "off"}},
        }
    )
    result = asyncio.run(provider.test_connection())
    assert result.ok is True
    assert result.capabilities is not None
    assert result.capabilities.context_window == 1_000_000
    assert result.capabilities.image_input is True
    assert client.post_calls[0]["json"]["reasoning_effort"] == "off"


def test_bootstrap_uses_env_reference_and_skips_non_chat_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "xkiro_base_url", BASE_URL)
    monkeypatch.setattr(settings, "xkiro_api_key", DUMMY_KEY)
    monkeypatch.setattr(
        settings,
        "xkiro_model_ids",
        f"{MODEL},sensenova/sensenova-u1.5-lite",
    )
    monkeypatch.setattr(
        bootstrap_module,
        "validate_provider_url",
        lambda *_: BASE_URL,
    )
    monkeypatch.setattr(
        bootstrap_module,
        "_fetch_catalog",
        lambda _: asyncio.sleep(
            0,
            result={
                MODEL: {
                    "id": MODEL,
                    "modality": "chat",
                    "display_name": "Qwen3.8 Omni Flash (Free)",
                    "capabilities": {"vision": True},
                    "context_length": 1_000_000,
                    "max_output_tokens": 65_536,
                },
                "sensenova/sensenova-u1.5-lite": {
                    "id": "sensenova/sensenova-u1.5-lite",
                    "modality": "image",
                },
            },
        ),
    )
    monkeypatch.setattr(bootstrap_module.repo, "list_providers", lambda: asyncio.sleep(0, result=[]))
    created: list[dict[str, Any]] = []

    async def fake_create(data: dict[str, Any]) -> None:
        created.append(data)

    monkeypatch.setattr(bootstrap_module.repo, "create_provider", fake_create)

    asyncio.run(bootstrap_module.bootstrap_xkiro_providers())

    assert len(created) == 1
    assert created[0]["model_id"] == MODEL
    assert created[0]["api_key"] is None
    assert created[0]["api_key_env"] == "XKIRO_API_KEY"
    assert created[0]["extra"]["extra_body"]["reasoning_effort"] == "off"
