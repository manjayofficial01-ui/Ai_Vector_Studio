"""`avel` — command-line batch vectorisation for Ai_Vector_Studio.

The CLI is deliberately thin: it uploads images, creates a server-side batch,
polls the same generation pipeline the UI uses, and extracts the result zip.
No certificate or sanitizer step is bypassed.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx

DEFAULT_API = "http://127.0.0.1:8000"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def _headers(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


def _collect(paths: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        path = Path(raw).expanduser().resolve()
        if path.is_dir():
            found.extend(
                child for child in sorted(path.iterdir()) if child.suffix.lower() in IMAGE_SUFFIXES
            )
        elif path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            found.append(path)
        else:
            raise SystemExit(f"Not an image or image directory: {path}")
    # Preserve order but remove duplicates.
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in found:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    if not unique:
        raise SystemExit("No supported images found")
    return unique


def _project(client: httpx.Client, title: str) -> str:
    response = client.post("/api/v1/projects", json={"title": title})
    response.raise_for_status()
    return response.json()["id"]


def _provider(client: httpx.Client, wanted: str | None) -> str:
    response = client.get("/api/v1/providers")
    response.raise_for_status()
    providers = response.json()
    if wanted:
        for provider in providers:
            if wanted in {provider["id"], provider["name"]}:
                return provider["id"]
        raise SystemExit(f"Provider not found: {wanted}")
    for provider in providers:
        if provider["type"] == "local-tracer":
            return provider["id"]
    if providers:
        return providers[0]["id"]
    raise SystemExit("No providers configured; add one in the desktop app first")


def _upload(client: httpx.Client, project_id: str, path: Path) -> str:
    with path.open("rb") as handle:
        response = client.post(
            "/api/v1/images",
            data={"project_id": project_id},
            files={"file": (path.name, handle, "application/octet-stream")},
        )
    response.raise_for_status()
    return response.json()["id"]


def _wait_batch(client: httpx.Client, batch_id: str, poll: float = 1.0) -> dict[str, Any]:
    last = ""
    while True:
        response = client.get(f"/api/v1/batches/{batch_id}")
        response.raise_for_status()
        batch = response.json()
        line = f"{batch['status']}  " + " ".join(
            f"{item['image_id'][:8]}={item['status']}" for item in batch["items"]
        )
        if line != last:
            print(line, flush=True)
            last = line
        if batch["status"] in {"completed", "partial", "failed"}:
            return batch
        time.sleep(poll)


def _safe_extract(archive: zipfile.ZipFile, destination: Path) -> None:
    destination = destination.resolve()
    for info in archive.infolist():
        target = (destination / info.filename).resolve()
        if destination not in target.parents and target != destination:
            raise SystemExit(f"Refusing zip-slip path: {info.filename}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise SystemExit(f"Refusing symlink in result zip: {info.filename}")
    archive.extractall(destination)


def vectorize(args: argparse.Namespace) -> int:
    images = _collect(args.inputs)
    plan = {
        "api": args.api,
        "provider": args.provider or "local-tracer",
        "images": [str(path) for path in images],
        "formats": [item.strip() for item in args.format.split(",") if item.strip()],
        "jobs": args.jobs,
        "out": str(Path(args.out).expanduser().resolve()),
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return 0

    token = args.token or os.getenv("AVEL_TOKEN")
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=args.api, headers=_headers(token), timeout=120.0) as client:
        project_id = _project(client, args.project)
        provider_id = _provider(client, args.provider)
        image_ids = [_upload(client, project_id, path) for path in images]
        response = client.post(
            "/api/v1/batches",
            json={
                "project_id": project_id,
                "image_ids": image_ids,
                "provider_id": provider_id,
                "settings": {"mode": args.mode},
                "output_formats": plan["formats"],
                "jobs": args.jobs,
            },
        )
        response.raise_for_status()
        batch_id = response.json()["id"]
        print(f"batch {batch_id}: {len(image_ids)} image(s)", flush=True)
        batch = _wait_batch(client, batch_id)
        download = client.get(f"/api/v1/batches/{batch_id}/download")
        download.raise_for_status()
        archive_path = out / f"batch-{batch_id}.zip"
        archive_path.write_bytes(download.content)
        with zipfile.ZipFile(archive_path) as archive:
            _safe_extract(archive, out)
        print(f"results: {archive_path}")
        return 0 if batch["status"] == "completed" else 2


def watch(args: argparse.Namespace) -> int:
    seen: set[Path] = set()
    print(f"watching {args.inputs} every {args.interval:g}s", flush=True)
    while True:
        current = set(_collect(args.inputs))
        new = sorted(current - seen)
        if new:
            child = argparse.Namespace(**vars(args))
            child.inputs = [str(path) for path in new]
            vectorize(child)
            seen.update(new)
        time.sleep(args.interval)


def benchmark(args: argparse.Namespace) -> int:
    """Measure the offline tracer directly — no server or API key needed."""
    from app.engines.benchmark import run_benchmark

    images = _collect(args.inputs)
    modes = tuple(item.strip() for item in args.modes.split(",") if item.strip())
    out = Path(args.out).expanduser().resolve()
    print(f"benchmarking {len(images)} image(s) in modes: {', '.join(modes)}", flush=True)
    report = run_benchmark(images, trace_modes=modes, output_dir=out)
    for mode, summary in report["summary"].items():
        print(
            f"{mode}: ssim={summary['mean_ssim']}  mae={summary['mean_pixel_mae']}  "
            f"bytes={summary['mean_svg_bytes']:.0f}  paths={summary['mean_paths']:.1f}  "
            f"duration={summary['mean_duration_ms']:.0f}ms",
            flush=True,
        )
    print(f"report: {out / 'benchmark-report.md'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="avel", description="Batch vectorise images with Ai_Vector_Studio")
    sub = parser.add_subparsers(dest="command", required=True)
    vector = sub.add_parser("vectorize", help="vectorise files or a directory")
    vector.add_argument("inputs", nargs="+")
    vector.add_argument("--out", default="./avel-out")
    vector.add_argument("--api", default=os.getenv("AVEL_API", DEFAULT_API))
    vector.add_argument("--token", default=None)
    vector.add_argument("--provider", default=None)
    vector.add_argument("--project", default="avel batch")
    vector.add_argument("--format", default="svg")
    vector.add_argument("--mode", default="auto", choices=["auto", "precision", "illustration", "photo", "custom"])
    vector.add_argument("--jobs", type=int, default=2)
    vector.add_argument("--dry-run", action="store_true")
    vector.set_defaults(func=vectorize)

    watch_parser = sub.add_parser("watch", help="watch a directory and vectorise new images")
    watch_parser.add_argument("inputs", nargs="+")
    watch_parser.add_argument("--out", default="./avel-out")
    watch_parser.add_argument("--api", default=os.getenv("AVEL_API", DEFAULT_API))
    watch_parser.add_argument("--token", default=None)
    watch_parser.add_argument("--provider", default=None)
    watch_parser.add_argument("--project", default="avel watch")
    watch_parser.add_argument("--format", default="svg")
    watch_parser.add_argument("--mode", default="auto", choices=["auto", "precision", "illustration", "photo", "custom"])
    watch_parser.add_argument("--jobs", type=int, default=2)
    watch_parser.add_argument("--interval", type=float, default=5.0)
    watch_parser.add_argument("--dry-run", action="store_true")
    watch_parser.set_defaults(func=watch)

    bench = sub.add_parser("benchmark", help="measure offline tracer fidelity and speed")
    bench.add_argument("inputs", nargs="+")
    bench.add_argument("--out", default="./avel-benchmark")
    bench.add_argument("--modes", default="outline,centerline", help="comma-separated: outline,centerline")
    bench.set_defaults(func=benchmark)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except httpx.HTTPStatusError as exc:
        print(f"API error {exc.response.status_code}: {exc.response.text}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
