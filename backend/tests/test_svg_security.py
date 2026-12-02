from __future__ import annotations

import re
from pathlib import Path

from app.engines.svg_security import (
    ALLOWED_ATTRIBUTES,
    XLINK_NS,
    XML_NS,
    sanitize_svg,
)
from app.engines.validation import validate_svg

VALID = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <defs><linearGradient id="g"><stop offset="0" stop-color="#fff"/></linearGradient></defs>
  <rect id="bg" x="0" y="0" width="100" height="100" fill="url(#g)"/>
</svg>"""


def test_valid_svg_passes() -> None:
    result = sanitize_svg(VALID)
    assert not result.errors
    assert "url(#g)" in (result.svg or "")


def test_script_and_event_handlers_removed() -> None:
    payload = VALID.replace(
        "<rect", '<script>alert(1)</script><rect onclick="alert(2)"'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert "script" not in (result.svg or "")
    assert "onclick" not in (result.svg or "")


def test_external_href_removed() -> None:
    payload = VALID.replace(
        "<rect", '<use id="u" href="https://evil.example/x.svg"/><rect'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert "evil.example" not in (result.svg or "")


def test_external_url_in_presentation_attribute_removed() -> None:
    payload = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<rect width="10" height="10" fill="url(https://evil.example/x.png)" '
        'stroke="url(data:image/png;base64,AAA)"/></svg>'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert "evil.example" not in (result.svg or "")
    assert "data:image" not in (result.svg or "")


def test_every_element_gets_a_stable_id() -> None:
    payload = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g><rect width="2" height="2"/></g></svg>'
    result = sanitize_svg(payload)
    assert "node-g-1" in (result.svg or "")
    assert "node-rect-1" in (result.svg or "")


def test_doctype_rejected() -> None:
    payload = '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>' + VALID
    result = sanitize_svg(payload)
    assert result.errors


def test_duplicate_ids_renamed() -> None:
    payload = VALID.replace('<rect id="bg"', '<rect id="g"')
    result = sanitize_svg(payload)
    assert any(issue.code == "duplicate-id" for issue in result.issues)
    assert "g-2" in (result.svg or "")


def test_raster_image_rejected() -> None:
    payload = VALID.replace("<rect", '<image href="data:image/png;base64,AAA"/><rect')
    result = sanitize_svg(payload)
    assert any("raster" in issue.message for issue in result.issues)
    assert "data:image" not in (result.svg or "")


def test_incomplete_document_is_marked_incomplete() -> None:
    result = validate_svg(VALID.replace("</svg>", ""))
    assert not result.valid
    assert not result.complete


def test_repair_closes_document() -> None:
    result = validate_svg(VALID.replace("</svg>", ""), repair=True)
    assert result.valid
    assert result.complete


def test_unsupported_attributes_are_removed_by_the_allow_list() -> None:
    payload = VALID.replace(
        '<rect id="bg"', '<rect id="bg" data-debug="leak" aria-hidden="true" aria-label="Background"'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert "data-debug" not in (result.svg or "")
    assert "aria-hidden" not in (result.svg or "")
    assert "aria-label" in (result.svg or "")
    removed = {issue.code for issue in result.issues}
    assert "unsupported-attribute" in removed


def test_sanitizer_reaches_a_fixed_point() -> None:
    payload = VALID.replace("</svg>", '<g><path d="M0 0 L1 1"/></g></svg>')
    first = sanitize_svg(payload)
    assert first.svg
    second = sanitize_svg(first.svg)
    assert second.svg == first.svg
    assert not second.errors


def test_client_allow_list_never_exceeds_server_allow_list() -> None:
    """The preview must not keep an attribute the server would strip on export."""
    client_source = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "engines"
        / "incrementalSvg.ts"
    ).read_text(encoding="utf-8")
    block = re.search(
        r"const ALLOWED_ATTRIBUTES = new Set\(\[(.*?)\]\);", client_source, re.S
    )
    assert block is not None
    client = set(re.findall(r"'([^']+)'", block.group(1)))
    # Namespace declarations are exempt on the server; the two qualified
    # attributes it supports are allow-listed by their expanded names.
    client -= {"xmlns", "xmlns:xlink"}
    qualified = {"xml:space": "{" + XML_NS + "}space", "xlink:href": "{" + XLINK_NS + "}href"}
    client = {qualified.get(name, name) for name in client}
    assert client <= ALLOWED_ATTRIBUTES | set(qualified.values()), sorted(
        client - ALLOWED_ATTRIBUTES - set(qualified.values())
    )


def test_external_url_targets_are_removed_from_presentation_attributes() -> None:
    payload = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<defs><linearGradient id="g"><stop offset="0" stop-color="#fff"/></linearGradient></defs>'
        '<rect width="10" height="10" fill="url(https://evil.example/x.png)" filter="url(#)"/>'
        '<circle cx="5" cy="5" r="2" fill="url(#g)"/></svg>'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert "evil.example" not in (result.svg or "")
    assert 'filter="url(#)"' not in (result.svg or "")
    assert 'fill="url(#g)"' in (result.svg or "")


def test_qualified_attributes_survive_with_the_same_names() -> None:
    payload = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10">'
        '<defs><rect id="r" width="2" height="2"/></defs>'
        '<text xml:space="preserve">a  b</text>'
        '<use xlink:href="#r"/>'
        '<use xlink:href="https://evil.example/x.svg"/>'
        '</svg>'
    )
    result = sanitize_svg(payload)
    assert not result.errors
    assert 'xml:space="preserve"' in (result.svg or "")
    assert 'xlink:href="#r"' in (result.svg or "")
    assert "evil.example" not in (result.svg or "")
