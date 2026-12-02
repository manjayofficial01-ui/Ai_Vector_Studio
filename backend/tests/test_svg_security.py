from __future__ import annotations

from app.engines.svg_security import sanitize_svg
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
