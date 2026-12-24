"""Verify independent territory repaint in both offline HDX map previews."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger
from PIL import Image, ImageChops


def check_view(directory: Path, name: str, metadata: dict, rows: list) -> int:
    """Repaint every territory and compare all changed pixels to the owner raster."""
    for filename, digest in metadata["sha256"].items():
        if sha256((directory / filename).read_bytes()).hexdigest() != digest:
            raise ValueError("Raster checksum mismatch")
    with Image.open(directory / f"{name}-owners.png") as raster:
        owners = raster.copy()
    with Image.open(directory / f"{name}-outline.png") as raster:
        borders = raster.copy()
    with Image.open(directory / f"{name}-preview.png") as raster:
        neutral = raster.convert("RGB")
    if set(owners.getdata()) != set(range(28)):
        raise ValueError("Unexpected owner indices")
    if set(borders.getdata()) != {0, 128, 255}:
        raise ValueError("Unexpected outline indices")
    visible = borders.point(lambda value: 255 if value == 0 else 0)
    for row in rows:
        index = row["index"]
        selected = owners.point([255 if i == index else 0 for i in range(256)])
        mask = ImageChops.darker(selected, visible)
        result = neutral.copy()
        result.paste("#f4ebcf", mask=mask)
        diff = ImageChops.difference(result, neutral).convert("L")
        actual = diff.point([0] + [255] * 255)
        if actual.tobytes() != mask.tobytes() or not actual.getbbox():
            raise ValueError(f"Unexpected repaint for {row['pcode']}")
        if actual.histogram()[255] != metadata["visible_pixels"][index - 1]:
            raise ValueError("Repaint count mismatch")
    return len(rows)


def main() -> None:
    """Validate generated files in a supplied preview directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.directory / "manifest.json").read_bytes())
    rows = manifest["regions"]
    if [row["index"] for row in rows] != list(range(1, 28)):
        raise ValueError("Unexpected region table")
    for name in ("fullscreen", "dashboard"):
        count = check_view(args.directory, name, manifest["views"][name], rows)
        logger.info("{} passed {} independent raster repaint cases", name, count)


if __name__ == "__main__":
    main()
