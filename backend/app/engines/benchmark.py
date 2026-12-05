"""Repeatable tracer benchmark (review 4.10).

The review's core criticism was that quality claims had no repeatable
measurement. This harness measures the offline tracer on a set of images and
produces a machine-readable JSON report plus a Markdown summary:

* duration — wall-clock tracing time per image,
* svg_bytes / elements / paths — output size and complexity,
* ssim / pixel_mae / colour similarity — visual fidelity of the re-rendered
  SVG against the source image (descriptive diagnostics, not an accuracy
  score; see app.engines.fidelity for the metric caveats).

Rasterization uses resvg so the benchmark is deterministic and does not need a
browser. The harness never touches the database or the network.
"""

from __future__ import annotations

import base64
import io
import json
import statistics
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import resvg_py
from PIL import Image

from app.models.schemas import GenerationSettings
from app.engines.centerline import trace_centerline
from app.engines.fidelity import compare
from app.engines.tracer import trace_image_to_svg

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TRACE_FNS = {"outline": trace_image_to_svg, "centerline": trace_centerline}


def _data_url(data: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _render_svg(svg: str, long_edge: int = 512) -> bytes:
    """Rasterize an SVG to PNG bytes with resvg, capping the long edge."""
    png = resvg_py.svg_to_bytes(svg_string=svg)
    if isinstance(png, list):
        png = bytes(png)
    image = Image.open(io.BytesIO(png)).convert("RGB")
    if max(image.size) > long_edge:
        if image.width >= image.height:
            target = (long_edge, max(1, round(image.height * long_edge / image.width)))
        else:
            target = (max(1, round(image.width * long_edge / image.height)), long_edge)
        image = image.resize(target, Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _count_elements(svg: str) -> dict[str, int]:
    root = ET.fromstring(svg)
    elements = 0
    paths = 0
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in {"defs", "metadata"}:
            continue
        elements += 1
        if tag == "path":
            paths += 1
    return {"elements": elements, "paths": paths}


def _case(image_path: Path, mode: str) -> dict[str, Any]:
    trace = TRACE_FNS[mode]
    started = time.perf_counter()
    svg = trace(image_path, GenerationSettings(trace_mode=mode if mode == "centerline" else "outline"))
    duration_ms = int((time.perf_counter() - started) * 1000)

    counts = _count_elements(svg)
    rendered_png = _render_svg(svg)
    original = Image.open(image_path)
    metrics = compare(
        _data_url(_image_bytes(image_path), Image.MIME.get(original.format or "", "image/png")),
        _data_url(rendered_png, "image/png"),
    )

    return {
        "image": image_path.name,
        "mode": mode,
        "duration_ms": duration_ms,
        "svg_bytes": len(svg.encode("utf-8")),
        **counts,
        "ssim": metrics["ssim"],
        "pixel_mae": metrics["pixelMae"],
        "color_similarity": metrics["colorSimilarity"],
    }


def _image_bytes(image_path: Path) -> bytes:
    with Image.open(image_path) as image:
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")
        return buffer.getvalue()


def _aggregate(cases: list[dict[str, Any]]) -> dict[str, float]:
    keys = ("duration_ms", "svg_bytes", "elements", "paths", "ssim", "pixel_mae", "color_similarity")
    summary: dict[str, float] = {}
    for key in keys:
        values = [case[key] for case in cases]
        summary[f"mean_{key}"] = round(statistics.fmean(values), 4)
        summary[f"median_{key}"] = round(statistics.median(values), 4)
    return summary


def run_benchmark(
    image_paths: list[Path],
    trace_modes: tuple[str, ...] = ("outline", "centerline"),
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Trace every image in every mode, score fidelity, and report."""
    unknown = [mode for mode in trace_modes if mode not in TRACE_FNS]
    if unknown:
        raise ValueError(f"Unknown trace modes: {unknown}")
    files = [path for path in image_paths if path.suffix.lower() in SUPPORTED_SUFFIXES]
    if not files:
        raise ValueError("No supported images supplied to the benchmark")

    cases: list[dict[str, Any]] = []
    for path in sorted(files):
        for mode in trace_modes:
            cases.append(_case(path, mode))

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "images": len(files),
        "modes": list(trace_modes),
        "cases": cases,
        "summary": {
            mode: _aggregate([case for case in cases if case["mode"] == mode])
            for mode in trace_modes
        },
    }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "benchmark-report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        (output_dir / "benchmark-report.md").write_text(markdown_report(report), encoding="utf-8")
    return report


METRIC_LABELS = (
    ("mean_ssim", "SSIM (higher is better)"),
    ("mean_pixel_mae", "Pixel MAE (lower is better)"),
    ("mean_color_similarity", "Colour similarity"),
    ("mean_svg_bytes", "SVG bytes"),
    ("mean_paths", "Path count"),
    ("mean_duration_ms", "Duration (ms)"),
)


MODE_NOTES = {
    "centerline": (
        "Centreline output is stroke-only geometry for cutting machines; pixel "
        "fidelity against a filled source is intentionally low and not a defect."
    ),
}


def markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# Tracer benchmark",
        "",
        f"Generated {report['generated_at']} · {report['images']} image(s) · "
        f"{', '.join(report['modes'])}",
        "",
    ]
    for mode in report["modes"]:
        summary = report["summary"][mode]
        lines.append(f"## {mode}")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|---|---|")
        for key, label in METRIC_LABELS:
            lines.append(f"| {label} | {summary.get(key, '—')} |")
        lines.append("")
        if mode in MODE_NOTES:
            lines.append(f"> {MODE_NOTES[mode]}")
            lines.append("")
    lines.append("Metrics are descriptive diagnostics (see docs); they do not establish overall accuracy.")
    return "\n".join(lines)
