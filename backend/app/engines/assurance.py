"""Assurance stage: the deterministic pass between the model and the published artifact.

Order matters and each step is justified:

1. **Optimise** geometry first so the palette is validated against the
   geometry that will actually ship (the research's own instruction).
2. **Geometry cleanup** (seam filling, axis snapping, duplicate merging,
   viewBox normalisation, regrouping) — pure structure, so it runs before
   anything measures colour.
3. **Output mode** (grayscale / monochrome) — converts every paint, so it must
   precede any colour counting.
4. **Brand palette** — snaps paints to a supplied target set. Applied before
   the count contract because snapping can only ever reduce the number of
   distinct colours, never increase it.
5. **Enforce the palette** deterministically; report the cost. This is the
   hard contract and it always runs last of the colour passes.
6. **Accessibility** after optimisation, because the ``minimize`` preset
   strips ``title``/``desc`` and the two must not fight.
7. **Provenance** so the export can be traced to its run.
8. **Measure** last, on the final bytes, so the certificate describes what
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
    OutputReport,
    PaletteReport,
    delta_e_2000,
    measure,
    measure_with_fidelity,
)
from app.engines.geometry import (
    close_seams,
    merge_duplicates,
    normalize_viewbox,
    regroup,
    snap_to_axis,
)
from app.engines.optimization import optimize
from app.engines.palette import (
    PaletteResult,
    enforce_brand_palette,
    enforce_output_mode,
    enforce_palette,
)
from app.engines.preflight import run_preflight
from app.engines.provenance import CERTIFICATE_ID, PROVENANCE_ID, attach_metadata
from app.engines.spot_colors import apply_spot_colors
from app.engines.svg_security import sanitize_svg
from app.models.schemas import GenerationSettings


@dataclass
class AssuranceOutcome:
    svg: str
    certificate: ArtifactCertificate
    warnings: list[str] = field(default_factory=list)


def _hex_rgb(value: str) -> tuple[int, int, int] | None:
    raw = value.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(c * 2 for c in raw)
    if len(raw) != 6 or any(c not in "0123456789abcdefABCDEF" for c in raw):
        return None
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _delta_e_2000_pairs(merged: list[dict[str, Any]]) -> tuple[float, float]:
    """CIEDE2000 over the same merge pairs CIE76 already reports."""
    values: list[float] = []
    for entry in merged:
        source, target = _hex_rgb(str(entry.get("from", ""))), _hex_rgb(str(entry.get("to", "")))
        if source is None or target is None:
            continue
        values.append(delta_e_2000(source, target))
    if not values:
        return 0.0, 0.0
    return round(sum(values) / len(values), 4), round(max(values), 4)


def _palette_report(result: PaletteResult, certificate: ArtifactCertificate) -> PaletteReport:
    mean_2000, max_2000 = _delta_e_2000_pairs(result.merged)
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
        mean_delta_e_2000=mean_2000,
        max_delta_e_2000=max_2000,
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

    # 2. Geometry cleanup (seam filling, axis snapping, duplicate merging,
    #    viewBox normalisation, regrouping) — pure structure before colour passes.
    geometry_passes = []
    if settings.seam_fill:
        geometry_passes.append(close_seams(current))
    if settings.snap_to_axis:
        geometry_passes.append(snap_to_axis(current))
    geometry_passes.append(merge_duplicates(current))
    geometry_passes.append(normalize_viewbox(current))
    if settings.group_by in {"color", "semantic"}:
        geometry_passes.append(regroup(current, settings.group_by))

    for geom_result in geometry_passes:
        if geom_result.divergence == "rejected-by-sanitizer":
            warnings.append("Geometry cleanup rejected by security boundary; original geometry kept")
        elif geom_result.svg != current:
            current = geom_result.svg

    # 3. Output mode (grayscale / monochrome) — converts every paint, so it
    #    must run before anything counts colours.
    output = OutputReport(mode=settings.output_mode or "color")
    if settings.output_mode in {"grayscale", "monochrome"}:
        mode_result = enforce_output_mode(current, settings.output_mode, settings.monochrome_threshold)
        if mode_result.divergence == "rejected-by-sanitizer":
            warnings.append("Output mode rejected by security boundary; original colours kept")
        else:
            current = mode_result.svg
            output.converted = mode_result.converted

    # 3. Brand palette — snap/remap towards a supplied target set. Snapping can
    #    only reduce the number of distinct colours, which is why it precedes
    #    the count contract rather than following it.
    if settings.target_palette:
        brand = enforce_brand_palette(
            current,
            settings.target_palette,
            settings.palette_tolerance,
            settings.palette_remap,
        )
        if brand.divergence == "rejected-by-sanitizer":
            warnings.append("Brand palette rejected by security boundary; original colours kept")
        else:
            current = brand.svg
            output.target_palette = list(brand.target)
            output.target_snapped = brand.snapped
            output.target_remapped = brand.remapped
            output.target_unmatched = brand.unmatched
            output.target_delta_e_mean = brand.mean_delta_e
            output.target_delta_e_max = brand.max_delta_e
            output.tolerance = settings.palette_tolerance
            if brand.unmatched:
                warnings.append(
                    f"{brand.unmatched} colours were left untouched: none of the target "
                    f"palette sits within tolerance {settings.palette_tolerance}"
                )
    elif settings.palette_remap:
        brand = enforce_brand_palette(current, [], settings.palette_tolerance, settings.palette_remap)
        if brand.divergence == "rejected-by-sanitizer":
            warnings.append("Colour substitution rejected by security boundary; original colours kept")
        else:
            current = brand.svg
            output.target_remapped = brand.remapped

    # 4. Palette enforcement (deterministic guarantee, not a prompt request).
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

    # 4b. Named spot colours (production print). This runs after the count
    # contract so a named swatch cannot be merged away by palette enforcement.
    spot_swatches: list[dict[str, Any]] = []
    if settings.spot_colors:
        spot_result = apply_spot_colors(
            current,
            settings.spot_colors,
            settings.palette_tolerance,
            knockout=settings.knockout,
            overprint_fill=settings.overprint_fill,
            overprint_stroke=settings.overprint_stroke,
        )
        if spot_result.divergence == "rejected-by-sanitizer":
            warnings.append("Spot-colour mapping rejected by security boundary; original paints kept")
        else:
            current = spot_result.svg
            spot_swatches = spot_result.swatches
            output.spot_matched = spot_result.matched
            output.spot_unmatched = spot_result.unmatched
            output.knockout = settings.knockout
            if spot_result.unmatched:
                warnings.append(
                    f"{spot_result.unmatched} paints are outside the spot-colour tolerance and were left unchanged"
                )

    # 5. Accessibility semantics (opt-out leaves the document untouched).
    interim = measure(current)
    if settings.accessible:
        description = describe_artifact(source_label, interim, settings.mode)
        current, changes = ensure_accessibility(current, DEFAULT_TITLE, description)
        if any("rejected" in change for change in changes):
            warnings.append("Accessibility pass rejected by security boundary")

    # 6. Provenance (identifiers and digests only; never credentials).
    if provenance:
        current = attach_metadata(current, [(PROVENANCE_ID, json.dumps(provenance, sort_keys=True))])

    # 7. Final boundary and measurement of the published bytes.
    checked = sanitize_svg(current)
    if checked.errors or not checked.svg:
        warnings.append("Assurance output rejected by security boundary; pre-assurance artifact published")
        current = svg
        # Reports describe the published bytes, not work that was discarded.
        optimization = None
        palette = None
        output = OutputReport()

    preflight_report = None
    if settings.preflight:
        preflight_report = run_preflight(
            current,
            min_stroke_mm=settings.min_stroke_mm,
            min_gap_mm=settings.min_gap_mm,
            max_colors=settings.color_count if settings.color_mode != "unlimited" else None,
        )
        if not preflight_report.ok:
            warnings.append("Preflight found production-blocking issues; review the report before export")

    certificate = measure(current) if fidelity else measure_with_fidelity(current, reference_path)
    certificate.optimization = optimization
    certificate.palette = palette
    certificate.output = output
    certificate.preflight = preflight_report.model_dump(mode="json") if preflight_report else None
    certificate.spot_colors = spot_swatches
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
