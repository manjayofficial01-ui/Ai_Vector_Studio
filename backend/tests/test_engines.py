from __future__ import annotations

import asyncio

import pytest

from app.core.events import Event, EventBroker
from app.engines.continuation import decide_continuation, safe_merge
from app.engines.exporting import build_export
from app.engines.providers.base import validate_provider_url
from app.engines.providers.mock import build_mock_svg
from app.engines.synthesis import extract_svg
from app.engines.validation import validate_svg
from app.models.schemas import Capabilities, GenerationSettings
from tests.conftest import png_bytes

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'


def test_safe_merge_removes_overlap() -> None:
    merged = safe_merge("<svg><g>", "<g><rect/></svg>")
    assert merged == "<svg><g><rect/></svg>"


def test_safe_merge_rejects_second_root() -> None:
    with pytest.raises(ValueError):
        safe_merge("<svg></svg>", "<svg></svg>")


def test_continuation_blocked_without_capability() -> None:
    caps = Capabilities(continuation=False)
    decision = decide_continuation("<svg><g>", "length", caps, GenerationSettings(), 1, 4)
    assert decision.action == "blocked"


def test_mock_output_is_valid_svg() -> None:
    from pathlib import Path

    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "image.png"
        path.write_bytes(png_bytes())
        svg = build_mock_svg(path, "seed")
        assert extract_svg(svg) == svg.strip()
        assert validate_svg(svg).valid
        assert "<image" not in svg


def test_export_profiles() -> None:
    for profile in ("svg", "svg-browser", "svg-editor", "svg-compact"):
        result = build_export(SVG, profile)
        assert "svg" in result["mime"]
        assert validate_svg(result["content"]).valid


def test_export_profiles_keep_accessible_semantics() -> None:
    """Every SVG profile publishes a name, a description and a role."""
    from app.engines.svg_security import parse_xml

    for profile in ("svg", "svg-browser", "svg-editor", "svg-compact"):
        root = parse_xml(build_export(SVG, profile)["content"])
        children = [element.tag.split("}")[-1] for element in root]
        assert root.get("role") == "img"
        assert "title" in children and "desc" in children

    described = SVG.replace(">", "><desc>Existing description</desc>", 1)
    browser = parse_xml(build_export(described, "svg-browser")["content"])
    assert any(
        element.tag.split("}")[-1] == "desc" and element.text == "Existing description"
        for element in browser
    )


def test_event_wire_roundtrip() -> None:
    event = Event(job_id="job-wire", seq=7, type="job.started", data={"take": 1})
    restored = Event.from_wire(event.to_wire())
    assert restored.job_id == event.job_id
    assert restored.seq == event.seq
    assert restored.type == event.type
    assert restored.data == event.data


def test_broker_replays_event_emitted_before_subscriber_reads() -> None:
    broker = EventBroker("job-race")
    broker.emit("job.started", {"generationId": "job-race"})

    async def run() -> list[str]:
        types: list[str] = []
        async for event in broker.stream(0):
            types.append(event.type)
            if event.type == "job.started":
                break
        return types

    assert asyncio.run(run()) == ["job.started"]


def test_ssrf_guard_blocks_loopback_by_default() -> None:
    with pytest.raises(Exception):
        validate_provider_url("http://127.0.0.1:8000/v1", allow_local=False)
    assert validate_provider_url("http://127.0.0.1:8000/v1", allow_local=True).endswith("/v1")
