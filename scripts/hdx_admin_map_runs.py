"""Prepare neutral HDX map run tables for the existing RGB565 paint primitive."""

import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger
from PIL import Image

from hdx_admin_map_preview import SIZES, outlines

MANIFEST = "8afcd661bc7048450cdd5f4c8559f7b2130ef036c683ef88dea1a6534728ade6"
INNER, OUTER = 28, 29


def checked_image(base: Path, name: str, info: dict) -> Image.Image:
    """Read the pinned 8-bit pixel data for this view."""
    path = base / name
    if sha256(path.read_bytes()).hexdigest() != info["sha256"][name]:
        raise ValueError(f"Raster checksum mismatch for {name}")
    with Image.open(path) as image:
        if image.mode != "L" or image.size != tuple(info["size"]):
            raise ValueError(f"Unexpected raster format for {name}")
        return image.copy()


def simplify_dashboard(owner: Image.Image, protected: set[int]) -> Image.Image:
    """Trim one-pixel inland spurs while preserving coasts, cities and junctions."""
    result = owner.copy()
    pixels = result.load()
    width, height = result.size
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            center = pixels[x, y]
            if not center or center in protected:
                continue
            adjacent = [
                pixels[x - 1, y],
                pixels[x + 1, y],
                pixels[x, y - 1],
                pixels[x, y + 1],
            ]
            if adjacent.count(center) != 1:
                continue
            patch = [
                pixels[x + i, y + j] for i in (-1, 0, 1) for j in (-1, 0, 1)
            ]
            neighbors = set(patch) - {center}
            if len(neighbors) != 1 or patch.count(center) != 2:
                continue
            other = neighbors.pop()
            if other and other not in protected:
                pixels[x, y] = other
    return result


def make_labels(owner: Image.Image, edge: Image.Image) -> Image.Image:
    """Assign independent colors to internal and external borders."""
    labels = owner.copy()
    labels.paste(INNER, mask=edge.point(lambda p: 255 if p == 128 else 0))
    labels.paste(OUTER, mask=edge.point(lambda p: 255 if p == 255 else 0))
    if set(labels.tobytes()) != set(range(OUTER + 1)):
        raise ValueError("Missing region or border")
    return labels


def write_header(dest: Path, view: str, labels: Image.Image) -> int:
    """Group contiguous spans by label and append the final sentinel offset."""
    groups = [[] for _ in range(OUTER + 1)]
    offset = 0
    for label, group in groupby(labels.tobytes()):
        length = sum(1 for _ in group)
        if label:
            for start in range(offset, offset + length, 65535):
                groups[label].append(
                    (start, min(65535, offset + length - start))
                )
        offset += length
    starts = [0]
    for rows in groups:
        starts.append(starts[-1] + len(rows))
    lines = [
        "#pragma once",
        '#include "usp_map_render_primitives.h"',
        f"namespace hdx_{view} {{",
        f"constexpr uint32_t WIDTH={labels.width}, HEIGHT={labels.height};",
        "constexpr uint8_t INNER=28, OUTER=29;",
        "constexpr uint32_t STARTS[]={" + ",".join(map(str, starts)) + "};",
        "constexpr usp_map_render_primitives::Run RUNS[]={",
    ]
    for rows in groups:
        lines.extend(f"  {{{start}, {count}}}," for start, count in rows)
    lines.extend(["};", "}", ""])
    dest.write_text("\n".join(lines))
    return starts[-1]


def process(base: Path, dest: Path, view: str, manifest: dict) -> dict:
    """Produce one reviewable geometry, its C++ table and a neutral preview."""
    info = manifest["views"][view]
    owner = checked_image(base, f"{view}-owners.png", info)
    edge = checked_image(base, f"{view}-outline.png", info)
    cities = {r["index"] for r in manifest["regions"] if not r["legacy"]}
    if view == "dashboard":
        adjusted = simplify_dashboard(owner, cities)
        edge = outlines(adjusted)
    else:
        adjusted = owner
    labels = make_labels(adjusted, edge)
    adjusted.save(dest / f"{view}-owners.png")
    edge.save(dest / f"{view}-outline.png")
    colors = ["0d1721"] + ["25404d"] * 27 + ["809aa6", "cbdde2"]
    preview = Image.frombytes("P", labels.size, labels.tobytes())
    preview.putpalette(bytes.fromhex("".join(colors)))
    preview.convert("RGB").save(dest / f"{view}-preview.png")
    count = write_header(dest / f"{view}.h", view, labels)
    changes = sum(a != b for a, b in zip(owner.tobytes(), adjusted.tobytes()))
    return dict(runs=count, changed_owners=changes, size=list(labels.size))


def main() -> None:
    """Convert the verified baseline directory into a fresh review directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    raw = (args.baseline / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != MANIFEST or args.output.exists():
        parser.error(
            "Expected the verified v05 manifest and a fresh output path"
        )
    manifest = json.loads(raw)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        views = {v: process(args.baseline, stage, v, manifest) for v in SIZES}
        record = {
            k: manifest[k]
            for k in (
                "version",
                "credit",
                "source",
                "license",
                "layer_sha256",
                "regions",
            )
        }
        record.update(
            views=views,
            baseline_manifest_sha256=MANIFEST,
            changes="Raster projection, inland spur simplification, RGB565 run encoding",
        )
        (stage / "manifest.json").write_text(
            json.dumps(record, indent=2) + "\n"
        )
        stage.rename(args.output)
    logger.info("Generated fullscreen and dashboard administrative run tables")


if __name__ == "__main__":
    main()
