"""Benchmark harness: deterministic tracer scoring without network or DB."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.engines.benchmark import markdown_report, run_benchmark


@pytest.fixture
def sample_images(tmp_path: Path) -> list[Path]:
    paths = []
    for index, colour in enumerate(((20, 120, 180), (200, 60, 40))):
        image = Image.new("RGB", (160, 120), (255, 255, 255))
        draw = ImageDraw.Draw(image)
        draw.ellipse((20, 20, 100, 100), fill=colour)
        draw.rectangle((90, 50, 150, 110), fill=(30, 30, 30))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        path = tmp_path / f"bench-{index}.png"
        path.write_bytes(buffer.getvalue())
        paths.append(path)
    return paths


def test_benchmark_reports_all_cases_and_summary(sample_images: list[Path]) -> None:
    report = run_benchmark(sample_images, trace_modes=("outline", "centerline"))
    assert report["images"] == 2
    assert len(report["cases"]) == 4  # 2 images x 2 modes
    for case in report["cases"]:
        assert case["svg_bytes"] > 0
        assert case["paths"] > 0
        assert 0.0 <= case["ssim"] <= 1.0
        assert case["duration_ms"] >= 0
    for mode, summary in report["summary"].items():
        assert summary["mean_ssim"] >= 0
        assert summary["mean_paths"] > 0


def test_benchmark_writes_json_and_markdown(sample_images: list[Path], tmp_path: Path) -> None:
    out = tmp_path / "bench-out"
    report = run_benchmark(sample_images, trace_modes=("outline",), output_dir=out)
    stored = json.loads((out / "benchmark-report.json").read_text(encoding="utf-8"))
    assert stored["generated_at"] == report["generated_at"]
    text = (out / "benchmark-report.md").read_text(encoding="utf-8")
    assert text.startswith("# Tracer benchmark")
    assert "## outline" in text


def test_benchmark_rejects_unknown_mode_and_empty_input(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unknown trace modes"):
        run_benchmark([tmp_path / "a.png"], trace_modes=("vector",))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="No supported images"):
        run_benchmark([tmp_path], trace_modes=("outline",))


def test_markdown_report_contains_metric_rows(sample_images: list[Path]) -> None:
    report = run_benchmark(sample_images, trace_modes=("centerline",))
    text = markdown_report(report)
    assert "| SSIM (higher is better) |" in text
    assert "| Duration (ms) |" in text
