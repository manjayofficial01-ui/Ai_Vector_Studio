"""Assurance stage: the deterministic pass between the model and the published artifact.

Order matters and each step is justified:

1. **Optimise** geometry first so the palette is validated against the
   geometry that will actually ship (the research's own instruction).
2. **Enforce the palette** deterministically; report the cost.
3. **Accessibility** after optimisation, because the ``minimize`` preset
   strips ``title``/``desc`` and the two must not fight.
4. **Provenance** so the export can be traced to its run.
5. **Measure** last, on the final bytes, so the certificate describes what
   is published rather than what was requested.

Every step receives sanitized SVG and returns sanitized SVG; if any step
produces something the sanitizer rejects, the previous artifact is kept and
the rejection is reported.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.engines.accessibility import DEFAULT_TITLE, describe_artifact, ensure_accessibility
from app.engines.artifact import (
    ArtifactCertificate,
    FidelityReport,
    OptimizationReport,
    PaletteReport,
    measure,
    measure_with_fidelity,
)
from app.engines.optimization import optimize
from app.engines.palette import PaletteResult, enforce_palette
from app.engines.provenance import CERTIFICATE_ID, PROVENANCE_ID, attach_metadata
from app.engines.svg_security import sanitize_svg
from app.models.schemas import GenerationSettings


@dataclass
class AssuranceOutcome:
    svg: str
    certificate: ArtifactCertificate
    warnings: list[str] = field(default_factory=list)


def _palette_report(result: PaletteResult, certificate: ArtifactCertificate) -> PaletteReport:
    return PaletteReport(
        requested=result.requested,
        mode=result.mode,
        before=result.before_opaque,
        after=result.after_opaque,
        before_opaque=result.before_opaque,
        after_opaque=result.after_opaque,
        after_actual=certificate.colors.actual,
        merged=result.merged,
        collapsed_gradients=result.collapsed_gradients,
        redundant_boundaries=result.redundant_neighbours,
        mean_delta_e=result.mean_delta_e,
        max_delta_e=result.max_delta_e,
        divergence=result.divergence,
    )


def assure(
    svg: str,
    settings: GenerationSettings,
    *,
    reference_path: str | None = None,
    provenance: dict[str, Any] | None = None,
    source_label: str = "the reference image",
    fidelity: FidelityReport | None = None,
) -> AssuranceOutcome:
    """Run the deterministic assurance pass over one sanitized artifact."""
    warnings: list[str] = []
    before = measure(svg)
    current = svg

    # 1. Geometry optimisation (opt-in; off preserves model-authored bytes exactly).
    optimization: OptimizationReport | None = None
    preset = settings.optimize_preset
    if preset and preset != "none":
        result = optimize(current, preset)
        rejected = any("rejected" in change.lower() for change in result["changes"])
        if rejected:
            warnings.append("Optimization rejected by security boundary; original geometry kept")
        elif result["svg"] != current:
            current = result["svg"]
            after_nodes = measure(current).geometry.nodes
            optimization = OptimizationReport(
                preset=preset,
                before_nodes=before.geometry.nodes,
                after_nodes=after_nodes,
                before_bytes=len(svg.encode("utf-8")),
                after_bytes=len(current.encode("utf-8")),
                changes=list(result["changes"]),
            )

    # 2. Palette enforcement (deterministic guarantee, not a prompt request).
    palette: PaletteReport | None = None
    if settings.color_mode != "unlimited" and settings.color_count:
        result = enforce_palette(
            current,
            settings.color_count,
            settings.color_mode,
            settings.count_transparency,
        )
        if result.divergence == "rejected-by-sanitizer":
            warnings.append("Palette enforcement rejected by security boundary; original palette kept")
        else:
            current = result.svg
            palette = _palette_report(result, measure(current))
            if palette.after_actual > settings.color_count:
                warnings.append(
                    f"Palette holds {palette.after_actual} RGBA values; target was {settings.color_count} "
                    "opaque colours (translucent tints are preserved)"
                )
            if result.divergence == "exceeds-target":
                warnings.append(
                    f"Palette holds {result.after_opaque} colours; target was {settings.color_count}"
                )
            elif result.divergence == "fewer-distinct-colors-than-requested":
                warnings.append(
                    f"Source has only {result.after_opaque} distinct colours; exact target {settings.color_count} not reachable"
                )

    # 3. Accessibility semantics (opt-out leaves the document untouched).
    interim = measure(current)
    if settings.accessible:
        description = describe_artifact(source_label, interim, settings.mode)
        current, changes = ensure_accessibility(current, DEFAULT_TITLE, description)
        if any("rejected" in change for change in changes):
            warnings.append("Accessibility pass rejected by security boundary")

    # 4. Provenance (identifiers and digests only; never credentials).
    if provenance:
        current = attach_metadata(current, [(PROVENANCE_ID, json.dumps(provenance, sort_keys=True))])

    # 5. Final boundary and measurement of the published bytes.
    checked = sanitize_svg(current)
    if checked.errors or not checked.svg:
        warnings.append("Assurance output rejected by security boundary; pre-assurance artifact published")
        current = svg
        # Reports describe the published bytes, not work that was discarded.
        optimization = None
        palette = None

    certificate = measure(current) if fidelity else measure_with_fidelity(current, reference_path)
    certificate.optimization = optimization
    certificate.palette = palette
    if fidelity is not None:  # an explicit report wins over measuring the reference
        certificate.fidelity = fidelity
    certificate.warnings = list(warnings)
    return AssuranceOutcome(current, certificate, warnings)


def attach_certificate(svg: str, certificate: ArtifactCertificate, provenance: dict | None = None) -> str:
    """Attach the certificate (and provenance when given) as metadata blocks on an export."""
    blocks: list[tuple[str, str]] = []
    if provenance:
        blocks.append((PROVENANCE_ID, json.dumps(provenance, sort_keys=True)))
    # The certificate is always published, even on a direct export with no
    # provenance. Reserve its slot before the size-convergence loop rewrites it.
    blocks.append((CERTIFICATE_ID, ""))
    payload = certificate.model_dump(mode="json", by_alias=True, exclude={"fidelity"})
    # The published size includes the metadata being embedded, so converge on
    # a payload whose recorded size matches the bytes it describes.
    for _ in range(4):
        blocks[-1] = (CERTIFICATE_ID, json.dumps(payload, sort_keys=True))
        attached = attach_metadata(svg, blocks)
        actual = len(attached.encode("utf-8"))
        if actual == payload["size_bytes"]:
            break
        payload["size_bytes"] = actual
    certificate.size_bytes = actual
    return attached


__all__ = ["AssuranceOutcome", "assure", "attach_certificate", "CERTIFICATE_ID", "PROVENANCE_ID"]
