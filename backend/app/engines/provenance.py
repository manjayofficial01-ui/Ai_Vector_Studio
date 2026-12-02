"""Artifact provenance.

An exported SVG should be able to say which run produced it without ever
carrying credential material. The provenance record names identifiers and a
digest of the settings; the API key is never part of it, by construction
and by test.
"""

from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET

from app.engines.svg_security import localname, parse_xml, sanitize_svg

PROVENANCE_SCHEMA = "vector-studio/provenance/1"
PROVENANCE_ID = "vs-provenance"
CERTIFICATE_ID = "vs-certificate"
GENERATOR = "Ai_Vector_Studio"

ALLOWED_PROVENANCE_KEYS = frozenset(
    {
        "schema",
        "generator",
        "generationId",
        "providerId",
        "providerType",
        "modelId",
        "mode",
        "settingsDigest",
        "createdAt",
    }
)


def settings_digest(settings: dict) -> str:
    canonical = json.dumps(settings, sort_keys=True, separators=(",", ":"), default=str)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def build_provenance(
    *,
    generation_id: str,
    settings: dict,
    provider: dict | None = None,
    mode: str | None = None,
    created_at: str | None = None,
) -> dict:
    record = {
        "schema": PROVENANCE_SCHEMA,
        "generator": GENERATOR,
        "generationId": generation_id,
        "providerId": (provider or {}).get("id"),
        "providerType": (provider or {}).get("type"),
        "modelId": (provider or {}).get("model_id"),
        "mode": mode or settings.get("mode"),
        "settingsDigest": settings_digest(settings),
        "createdAt": created_at,
    }
    # Defence in depth: only the allow-listed keys leave this function.
    return {key: value for key, value in record.items() if key in ALLOWED_PROVENANCE_KEYS}


def _upsert_metadata(root: ET.Element, identifier: str, payload: str) -> bool:
    for element in root:
        if localname(element.tag) == "metadata" and element.get("id") == identifier:
            element.text = payload
            return True
    metadata = ET.Element("metadata")
    metadata.set("id", identifier)
    metadata.text = payload
    root.append(metadata)
    return False


def attach_metadata(svg: str, blocks: list[tuple[str, str]]) -> str:
    """Attach ``(identifier, json_payload)`` metadata blocks. Returns sanitized SVG.

    A sanitizer failure returns the input unchanged; provenance is never worth
    losing the artifact over.
    """
    root = parse_xml(svg)
    for identifier, payload in blocks:
        _upsert_metadata(root, identifier, payload)
    serialised = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    checked = sanitize_svg(serialised)
    if checked.errors or not checked.svg:
        return svg
    return checked.svg


def read_metadata(svg: str, identifier: str) -> dict | None:
    try:
        root = parse_xml(svg)
    except Exception:
        return None
    for element in root:
        if localname(element.tag) == "metadata" and element.get("id") == identifier:
            try:
                return json.loads(element.text or "{}")
            except json.JSONDecodeError:
                return None
    return None
