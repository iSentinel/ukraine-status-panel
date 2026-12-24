#!/usr/bin/env python3
"""Generate fast fullscreen map assets from canonical binary geometry."""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from PIL import Image

from map_asset_publication import publish_tree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "dashboard-map-0.115.44"
GEOMETRY = SOURCE / "geometry.json"
OUTPUT = SOURCE / "fullscreen-fast"
BACKGROUND = (0x07, 0x11, 0x1F)
OUTLINE_COLOR = (0x91, 0xA8, 0xB2)


def _load_outline(view: dict) -> Image.Image:
    """Load the canonical fullscreen outline and validate dimensions."""
    outline = Image.open(SOURCE / view["outline"]).convert("L")
    expected_size = (view["width"], view["height"])
    if outline.size != expected_size:
        raise RuntimeError(
            f"fullscreen outline size {outline.size} != {expected_size}"
        )
    return outline


def _save_base(outline: Image.Image, stage: Path) -> None:
    """Render the original opaque map base without changing pixel values."""
    base = Image.new("RGB", outline.size, BACKGROUND)
    base_pixels = base.load()
    outline_pixels = outline.load()
    for y in range(outline.height):
        for x in range(outline.width):
            if outline_pixels[x, y]:
                base_pixels[x, y] = OUTLINE_COLOR
    base.save(stage / "base-rgb565.png", optimize=True)


def _save_region(iso: str, meta: dict, source_masks: Path,
                 masks_out: Path, outline: Image.Image) -> int:
    """Remove outline pixels from a region and return their count."""
    filename = f"region-{iso.lower()}.png"
    mask = Image.open(source_masks / filename).convert("L")
    expected = (meta["width"], meta["height"])
    if mask.size != expected:
        raise RuntimeError(f"{filename}: size {mask.size} != {expected}")
    pixels = mask.load()
    outline_pixels = outline.load()
    removed = 0
    for yy in range(mask.height):
        canvas_y = meta["y"] + yy
        for xx in range(mask.width):
            if not pixels[xx, yy]:
                continue
            canvas_x = meta["x"] + xx
            if outline_pixels[canvas_x, canvas_y]:
                pixels[xx, yy] = 0
                removed += 1
    mask.save(masks_out / filename, optimize=True)
    return removed


def _build(stage: Path) -> dict:
    """Build the complete resource set before publishing any files."""
    geometry = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    view = geometry["views"]["fullscreen"]
    outline = _load_outline(view)
    masks_out = stage / "masks-binary"
    masks_out.mkdir()
    _save_base(outline, stage)
    source_masks = SOURCE / view["mask_dir"]
    total_removed = 0
    for iso, meta in view["regions"].items():
        total_removed += _save_region(iso, meta, source_masks, masks_out,
                                      outline)

    metadata = {
        "source": str(SOURCE.relative_to(ROOT)),
        "base": "base-rgb565.png",
        "mask_dir": "masks-binary",
        "width": outline.width,
        "height": outline.height,
        "background": "#07111F",
        "outline": "#91A8B2",
        "outline_pixels_removed_from_regions": total_removed,
        "region_count": len(view["regions"]),
    }
    (stage / "metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata


def _publish(stage: Path, output: Path, check: bool) -> None:
    """Use the common non-replacing resource publication contract."""
    publish_tree(stage, output, check, "masks-binary",
                 ("base-rgb565.png", "metadata.json"), 66)


def main(argv: list[str] | None = None) -> None:
    """Verify existing resources or generate a new resource directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    output = args.output.absolute()
    if output.parent.resolve() != output.parent or not output.parent.is_dir():
        raise ValueError("Use an existing trusted output parent")
    with tempfile.TemporaryDirectory(prefix=".fast-stage-",
                                     dir=output.parent) as name:
        stage = Path(name)
        metadata = _build(stage)
        _publish(stage, output, args.check)
    print(
        "FULLSCREEN_FAST_ASSETS=PASS "
        f"regions={metadata['region_count']} "
        f"removed={metadata['outline_pixels_removed_from_regions']}"
    )



if __name__ == "__main__":
    main()
