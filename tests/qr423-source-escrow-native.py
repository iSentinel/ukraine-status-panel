#!/usr/bin/env python3
"""Fail closed when escrowed QR423 originals differ from historical hashes."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                  "20261119/qr423-historic-gap-forensics.json")
ESCROW = ROOT / ("artifacts/build-cache-clean-20261118/"
                 "qr423-six-source-escrow-20261119")


def digest(file: Path) -> str:
    """Read exact content without mutating any historical source."""
    return sha256(file.read_bytes()).hexdigest()


def verify(manifest: dict, original: dict) -> None:
    """Require every copied source to match the independent forensic pins."""
    saved = original["generated_cpp_mismatches"]
    expected = {row["relative_path"]: row["historical_reference_sha256"]
                for row in saved}
    if (len(expected) != 6 or manifest["count"] != 6
            or manifest["release_go"] is not False
            or manifest["original_ninja_index_found"] is not False
            or manifest["forensics_sha256"] != digest(HISTORY)):
        raise ValueError("QR423 source escrow is incomplete or overclaimed")
    items = manifest["files"]
    if len(items) != 6 or {row["path"] for row in items} != set(expected):
        raise ValueError("QR423 source identity was substituted")
    for item in items:
        name = item["path"]
        file = ESCROW / "sources" / name
        if (not file.is_file() or file.is_symlink()
                or item["sha256"] != expected[name]
                or digest(file) != expected[name]
                or item["size"] != file.stat().st_size):
            raise ValueError("QR423 escrow bytes changed: " + name)


def mutation_test(manifest: dict, original: dict) -> int:
    """Reject tampering with a SHA pin, release flag or Ninja claim."""
    attempts = (
        ("release_go", True),
        ("original_ninja_index_found", True),
        ("count", 5),
        ("forensics_sha256", "0" * 64),
    )
    rejected = 0
    for name, value in attempts:
        changed = deepcopy(manifest)
        changed[name] = value
        try:
            verify(changed, original)
        except ValueError:
            rejected += 1
    changed = deepcopy(manifest)
    changed["files"][0]["sha256"] = "f" * 64
    try:
        verify(changed, original)
    except ValueError:
        rejected += 1
    if rejected != 5:
        raise AssertionError("Tampered escrow evidence was accepted")
    return rejected


def main() -> None:
    """Verify six historical sources without touching device or build tree."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source = json.loads(HISTORY.read_text())
    manifest = json.loads((ESCROW / "manifest.json").read_text())
    verify(manifest, source)
    count = mutation_test(manifest, source)
    logger.info("QR423_SOURCE_ESCROW=PASS originals=6 "
                "negative_mutations={} original_ninja=MISSING "
                "release=NO_GO ota=0", count)


if __name__ == "__main__":
    main()
