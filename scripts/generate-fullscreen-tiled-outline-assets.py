#!/usr/bin/env python3
"""Generate cropped BINARY outline tiles for the fullscreen map."""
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
OUTPUT = SOURCE / "fullscreen-tiled"
TILES = OUTPUT / "outline-tiles"
COLS = 10
ROWS = 6


def _load_outline(view: dict) -> Image.Image:
    """Read the outline and verify its expected dimensions."""
    outline = Image.open(SOURCE / view["outline"]).convert("L")
    expected = (view["width"], view["height"])
    if outline.size != expected:
        raise RuntimeError(f"outline size {outline.size} != {expected}")
    return outline


def _save_tile(outline: Image.Image, row: int, col: int,
               tile_no: int, tiles: Path) -> dict | None:
    """Crop one nonempty grid cell and save its binary pixels."""
    x0 = col * outline.width // COLS
    x1 = (col + 1) * outline.width // COLS
    y0 = row * outline.height // ROWS
    y1 = (row + 1) * outline.height // ROWS
    cell = outline.crop((x0, y0, x1, y1))
    bbox = cell.getbbox()
    if bbox is None:
        return None
    bx0, by0, _, _ = bbox
    cropped = cell.crop(bbox).point(lambda p: 255 if p else 0)
    filename = f"outline-tile-{tile_no:02d}.png"
    cropped.save(tiles / filename, optimize=True)
    return {
        "id": f"fullscreen_outline_tile_{tile_no:02d}",
        "file": filename, "grid_col": col, "grid_row": row,
        "x": x0 + bx0, "y": y0 + by0,
        "width": cropped.width, "height": cropped.height,
        "raw_pixels": cropped.width * cropped.height,
    }


def _generate_tiles(outline: Image.Image, tiles: Path) -> list[dict]:
    """Generate nonempty tiles in the original row-major order."""
    records = []
    for row in range(ROWS):
        for col in range(COLS):
            record = _save_tile(outline, row, col, len(records), tiles)
            if record is not None:
                records.append(record)
    return records


def _verify_reconstruction(outline: Image.Image, records: list[dict],
                           tiles: Path | None = None) -> int:
    """Reconstruct the full outline and reject any binary pixel mismatch."""
    tiles = TILES if tiles is None else tiles
    reconstructed = Image.new("L", outline.size, 0)
    for rec in records:
        tile = Image.open(tiles / rec["file"]).convert("L")
        reconstructed.paste(tile, (rec["x"], rec["y"]), tile)
    mismatch = sum(
        1 for left, right in zip(outline.getdata(), reconstructed.getdata())
        if bool(left) != bool(right)
    )
    if mismatch:
        raise RuntimeError(f"tiled outline mismatch pixels={mismatch}")
    return mismatch


def _build(stage: Path) -> dict:
    """Build and verify a complete candidate without touching final output."""
    geometry = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    view = geometry["views"]["fullscreen"]
    outline = _load_outline(view)
    tiles = stage / "outline-tiles"
    tiles.mkdir()
    records = _generate_tiles(outline, tiles)
    raw_pixels = sum(rec["raw_pixels"] for rec in records)
    mismatch = _verify_reconstruction(outline, records, tiles)

    metadata = {
        "source": str(SOURCE.relative_to(ROOT)),
        "outline_source": view["outline"],
        "width": outline.width,
        "height": outline.height,
        "grid_cols": COLS,
        "grid_rows": ROWS,
        "tile_count": len(records),
        "raw_crop_pixels": raw_pixels,
        "raw_binary_bytes_estimate": (raw_pixels + 7) // 8,
        "outline_pixels": sum(1 for p in outline.getdata() if p),
        "reconstruction_diff_pixels": mismatch,
        "tiles": records,
    }
    (stage / "metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata


def _publish(stage: Path, output: Path, check: bool) -> None:
    """Use the common non-replacing resource publication contract."""
    publish_tree(stage, output, check, "outline-tiles",
                 ("metadata.json",), COLS * ROWS + 1)


def main(argv: list[str] | None = None) -> None:
    """Verify existing resources or generate into a fresh output directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    output = args.output.absolute()
    if output.parent.resolve() != output.parent or not output.parent.is_dir():
        raise ValueError("Use an existing trusted output parent")
    with tempfile.TemporaryDirectory(prefix=".outline-stage-",
                                     dir=output.parent) as name:
        stage = Path(name)
        metadata = _build(stage)
        _publish(stage, output, args.check)
    print(
        "FULLSCREEN_TILED_OUTLINE_GENERATE=PASS "
        f"grid={COLS}x{ROWS} tiles={metadata['tile_count']} "
        f"raw_binary_estimate={metadata['raw_binary_bytes_estimate']} "
        f"diff={metadata['reconstruction_diff_pixels']}"
    )



if __name__ == "__main__":
    main()
