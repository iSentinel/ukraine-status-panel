#!/usr/bin/env python3
"""Generate isolated source-only .458 Room quality colors from exact .457."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_release_contract import ensure_private_profile


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / ("firmware/ukraine-status-panel-power-style-"
                 "pilot-preview-0.115.457-dev.yaml")
TARGET = ROOT / ("firmware/ukraine-status-panel-room-palette-"
                 "pilot-preview-0.115.458-dev.yaml")
PARENT_SHA = "b3623a2f555d235003787edad2e655167ee13789211e796d9efaccee9a8d7d10"


def change(text: str, old: str, new: str) -> str:
    """Reject a drifted or ambiguous parent instead of altering production."""
    if text.count(old) != 1:
        raise ValueError("Expected exactly one Room .458 source anchor")
    return text.replace(old, new)


def derived() -> str:
    """Retain all original RGB values and change only three Room paint calls."""
    if sha256(PARENT.read_bytes()).hexdigest() != PARENT_SHA:
        raise ValueError("Original source-only .457 changed")
    source = PARENT.read_text()
    changes = (
        ('  firmware_version: "0.115.457-dev"',
         '  firmware_version: "0.115.458-dev"'),
        ("  build_path: .esphome/build/usp-power-style-pilot-preview-0-115-457",
         "  build_path: .esphome/build/usp-room-palette-pilot-preview-0-115-458"),
        ("    - include/usp_room_sensor_health.h\n",
         "    - include/usp_room_sensor_health.h\n"
         "    - include/usp_ui_room_quality_palette458.h\n"),
        ("id(room_temperature_value), cached ? 0xFACC15 : 0xF8FAFC",
         "id(room_temperature_value), usp_ui_room_quality_palette458::temperature(cached)"),
        ("id(room_humidity_value), cached ? 0xFACC15 : 0x38BDF8",
         "id(room_humidity_value), usp_ui_room_quality_palette458::humidity(cached)"),
        ("health == State::Live ? 0x4ADE80 : (health == State::Missing ? 0x91A8B2 : 0xFACC15)",
         "usp_ui_room_quality_palette458::status(health)"),
    )
    for old, new in changes:
        source = change(source, old, new)
    ensure_private_profile(TARGET, source)
    return source


def main() -> None:
    """Create only a new private source profile; never compile or flash."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    if args.output.resolve() != TARGET or TARGET.exists():
        parser.error("Only a new exact .458 staging target is supported")
    source = derived()
    with os.fdopen(os.open(TARGET, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        stream.write(source)
    logger.info("R43312_ROOM_PALETTE458=SOURCE_ONLY source_sha256={} ota=0",
                sha256(TARGET.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
