#!/usr/bin/env python3
"""Validate all R433-11 24px silhouettes and reproducible source hashes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger
from PIL import Image

KINDS = ("uav", "fpv", "recon", "missile",
         "ballistic", "kab", "mig31k", "unknown")
EXPECTED_SIZE = (24, 24)


def hamming(first, second):
    """Count differing monochrome pixels across two masks."""
    return sum(a != b for a, b in zip(first, second))


def validate(directory):
    """Reject missing, nonbinary, invisible, oversized, or duplicate artwork."""
    manifest = json.loads((directory / "asset-manifest.json").read_text())
    assert set(manifest["kinds"]) == set(KINDS)
    masks = {}
    for kind in KINDS:
        path = directory / f"threat-{kind}-24.png"
        raw = path.read_bytes()
        assert sha256(raw).hexdigest() == manifest["kinds"][kind]
        image = Image.open(path)
        assert image.size == EXPECTED_SIZE and image.mode == "L"
        assert set(image.getdata()) == {0, 255}
        assert image.getbbox() is not None
        assert 55 <= sum(bool(p) for p in image.getdata()) <= 350
        masks[kind] = list(image.getdata())
    differences = [hamming(masks[a], masks[b])
                   for i, a in enumerate(KINDS)
                   for b in KINDS[i + 1:]]
    assert min(differences) >= 18, "Indistinguishable silhouettes"
    return len(differences), min(differences)


def main():
    """Run pure-Python deterministic checks without compiling firmware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets-dir", type=Path, default=
                        Path(__file__).resolve().parents[1] /
                        "assets/threat-icons-r43311")
    args = parser.parse_args()
    pairs, distance = validate(args.assets_dir)
    logger.info("R43311_ASSETS_NATIVE=PASS icons={} pairs={} min_distance={}",
                len(KINDS), pairs, distance)


if __name__ == "__main__":
    main()
