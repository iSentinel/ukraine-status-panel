#!/usr/bin/env python3
"""Generate final visible map spans without changing its source geometry."""

import argparse
import hashlib
import json
from pathlib import Path

from loguru import logger
from PIL import Image

from map_asset_publication import publish_header

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/dashboard-map-0.115.44"


def labels() -> tuple[Image.Image, list[str]]:
    """Apply regions in the existing drawing order, then the outline."""
    geometry = json.loads((SOURCE / "geometry.json").read_text())
    view = geometry["views"]["fullscreen"]
    canvas = Image.new("L", (view["width"], view["height"]), 0)
    for index, (iso, box) in enumerate(view["regions"].items(), 1):
        path = (
            SOURCE
            / "fullscreen-fast/masks-binary"
            / f"region-{iso.lower()}.png"
        )
        mask = (
            Image.open(path)
            .convert("L")
            .point(lambda value: 255 if value else 0)
        )
        canvas.paste(index, (box["x"], box["y"]), mask)
    mask = Image.open(SOURCE / view["outline"]).convert("L")
    canvas.paste(26, (0, 0), mask.point(lambda value: 255 if value else 0))
    return canvas, list(view["regions"])


def spans(canvas: Image.Image) -> list[list[tuple[int, int]]]:
    """Group horizontal visible spans by their final color owner."""
    groups = [[] for _ in range(27)]
    pixels = canvas.tobytes()
    for y in range(canvas.height):
        row = pixels[y * canvas.width : (y + 1) * canvas.width]
        start = 0
        while start < len(row):
            end = start + 1
            while end < len(row) and row[end] == row[start]:
                end += 1
            if row[start]:
                groups[row[start]].append(
                    (y * canvas.width + start, end - start)
                )
            start = end
    return groups


def header(canvas: Image.Image,
           groups: list[list[tuple[int, int]]]) -> tuple[str, int]:
    """Write portable C++ data; no packed or unaligned memory access."""
    starts, records = [], []
    for group in groups:
        starts.append(len(records))
        records.extend(group)
    starts.append(len(records))
    lines = [
        "#pragma once",
        "#include <cstdint>",
        '#include "usp_map_render_primitives.h"',
        "namespace usp_map_cache_data {",
        "using Run = usp_map_render_primitives::Run;",
        f"constexpr uint16_t WIDTH = {canvas.width}, HEIGHT = {canvas.height};",
        "constexpr uint32_t STARTS[28] = {"
        + ",".join(map(str, starts))
        + "};",
        "constexpr Run RUNS[] = {",
    ]
    lines.extend(f"  {{{offset}, {length}}}," for offset, length in records)
    lines.extend(["};", "}  // namespace usp_map_cache_data", ""])
    return "\n".join(lines), len(records)


def _publish_header(target: Path, content: str, check: bool) -> None:
    """Use the shared exclusive header publication contract."""
    publish_header(target, content, check)


def main() -> None:
    """Generate an asset or check that the saved one remains reproducible."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "include/usp_fullscreen_map_runs.h")
    args = parser.parse_args()
    canvas, regions = labels()
    content, count = header(canvas, spans(canvas))
    _publish_header(args.output, content, args.check)
    logger.info(
        "Map spans: {} regions={} buffer_bytes={} source_sha256={}",
        count,
        len(regions),
        canvas.width * canvas.height * 2,
        hashlib.sha256(canvas.tobytes()).hexdigest(),
    )


if __name__ == "__main__":
    main()
