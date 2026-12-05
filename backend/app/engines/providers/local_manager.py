"""Detect local OpenAI-compatible AI runtimes on loopback.

The settings dialog offers "Detect local runtimes" for the local-model
provider type. This module owns that scan: it probes the well-known ports of
the runtimes people actually run (Ollama, LM Studio, llama.cpp server, Jan,
LiteLLM, text-generation-webui, vLLM), asks each for its OpenAI model
catalogue, and returns the ones that answer.

Security properties:

* Every probe targets ``127.0.0.1`` — the host is hard-coded, not taken from
  user input, so the scan can never be pointed at another machine.
* No credentials are sent, stored or logged; local runtimes are keyless.
* Probe results are size-capped and parse errors are contained per port.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from app.models.schemas import LocalRuntime, LocalRuntimeScanResult, ModelOption

SCAN_HOST = "127.0.0.1"
PROBE_TIMEOUT = 1.5
MAX_MODELS_PER_RUNTIME = 200

# (kind, default port). Sorted so results are deterministic when several
# runtimes happen to listen simultaneously.
KNOWN_RUNTIMES: tuple[tuple[str, int], ...] = (
    ("ollama", 11434),
    ("lm-studio", 1234),
    ("llama.cpp", 8080),
    ("jan", 1337),
    ("litellm", 4000),
    ("text-generation-webui", 5000),
    ("vllm", 8000),
    ("sglang", 30000),
)

_CATALOGUE_KEYS = ("data", "models", "result", "items", "results")


def _catalogue_entries(payload: Any) -> list[Any]:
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
    display = entry.get("display_name") or entry.get("displayName")
    if not isinstance(display, str) or not display.strip() or display.strip() == identifier:
        display = None
    return ModelOption(
        id=identifier.strip(),
        display_name=display.strip() if display else None,
        modality=None,
        owned_by=None,
    )


def _parse_ports(raw: str | None) -> list[int]:
    """Parse an optional comma-separated extra-port list into a safe range."""
    if not raw:
        return []
    ports: list[int] = []
    for chunk in raw.replace(";", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            port = int(chunk)
        except ValueError:
            continue
        if 1 <= port <= 65535:
            ports.append(port)
    return sorted(set(ports))


async def _probe(client: httpx.AsyncClient, kind: str, port: int) -> LocalRuntime | None:
    base = f"http://{SCAN_HOST}:{port}"
    started = time.monotonic()
    try:
        response = await client.get(f"{base}/v1/models")
    except httpx.HTTPError:
        return None
    if response.status_code >= 400:
        return None
    try:
        payload = response.json()
    except ValueError:
        return None

    options: list[ModelOption] = []
    seen: set[str] = set()
    for entry in _catalogue_entries(payload):
        option = _as_option(entry)
        if option is None or option.id in seen:
            continue
        seen.add(option.id)
        options.append(option)
        if len(options) >= MAX_MODELS_PER_RUNTIME:
            break
    if not options:
        return None
    options.sort(key=lambda option: option.id.lower())
    return LocalRuntime(
        kind=kind,
        base_url=base,
        models=options,
        latency_ms=int((time.monotonic() - started) * 1000),
    )


async def scan_local_runtimes(extra_ports: str | None = None) -> LocalRuntimeScanResult:
    """Probe the known loopback runtime ports and return responsive ones."""
    targets: list[tuple[str, int]] = list(KNOWN_RUNTIMES)
    known_ports = {port for _, port in KNOWN_RUNTIMES}
    for port in _parse_ports(extra_ports):
        if port not in known_ports:
            targets.append(("unknown", port))

    scanned = [f"{SCAN_HOST}:{port}" for _, port in targets]
    async with httpx.AsyncClient(timeout=PROBE_TIMEOUT) as client:
        results = list(
            await asyncio.gather(*(_probe(client, kind, port) for kind, port in targets))
        )

    runtimes = [r for r in results if r is not None]
    runtimes.sort(key=lambda r: (r.base_url, r.kind))
    if runtimes:
        message = (
            f"{len(runtimes)} local runtime(s) found: "
            + ", ".join(f"{r.kind} ({len(r.models)} models)" for r in runtimes)
        )
    else:
        message = (
            "No local AI runtime found on loopback. Start Ollama, LM Studio, "
            "llama.cpp server or another OpenAI-compatible server, then scan again."
        )
    return LocalRuntimeScanResult(ok=bool(runtimes), runtimes=runtimes, message=message, scanned=scanned)
