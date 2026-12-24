#!/usr/bin/env python3
"""Freeze exact .458 offline images, compiler graph and source closure."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ("firmware/.esphome/.esphome/build/"
                "usp-room-palette-pilot-preview-0-115-458")
BASE = ROOT / "artifacts/review433-r43312-room-palette458-20261120"
DEST = BASE / "frozen-458"
PRIOR = ROOT / ("artifacts/review433-outage-date453-20261119/"
                "frozen-453/build-evidence.json")
EXPECTED = {
    "firmware.ota.bin": "ae327ba3849b3e5a5f402a9194ab7655301b52c1cccfe02e9d69fb1cf0dc972d",
    "firmware.factory.bin": "d5df1882a4305e29fdfacfa814810a7afeda3eccfc1587bf0fca33f9d6dc6a72",
    "firmware.elf": "25cffb66fd7b7e2c01e397f38c8d51ad571b5cd111acab7138dff0260063c359",
    "compile_commands.json": "d2511763a8ac499cbd6af3fdf19711a39eccfd84d334b35d03f672ee6f3a0b71",
}
SOURCE = {
    "firmware/ukraine-status-panel-room-palette-pilot-preview-0.115.458-dev.yaml":
        "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    "include/usp_ui_power_quality_palette457.h":
        "a45278bdbfe194241fb3eecf4b1ea54a01b6a9dd9732d2f3186e9a8f84ac8aa5",
    "include/usp_power_atomic_text457.h":
        "787c9759538a48b9337b3ed3c385936f0ca57113c1acc1920cc10f905c49bb07",
    "include/usp_ui_room_quality_palette458.h":
        "9061ffbb516c9926f59c2474d134934fff909c7cea761611d1482ad85b83b924",
    "generated/src/main.cpp":
        "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7",
}


def digest(path: Path) -> str:
    """Compute immutable evidence SHA without reading entire images into RAM."""
    checksum = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def pin_input_sources() -> dict:
    """Require every original .453 source SHA plus all new preview headers."""
    earlier = json.loads(PRIOR.read_text())["source_pins"]
    if len(earlier) != 618:
        raise ValueError("Historical .453 source closure changed")
    for name, value in earlier.items():
        if digest(ROOT / name) != value:
            raise ValueError("Original source closure drifted: " + name)
    for name, value in SOURCE.items():
        source = BUILD / "src/main.cpp" if name.startswith("generated/") else ROOT / name
        if digest(source) != value:
            raise ValueError("New .458 source mismatch: " + name)
    return {**earlier, **SOURCE}


def freeze_images() -> dict:
    """Copy only proven ELF/OTA/factory/compile DB to a new read-only directory."""
    DEST.mkdir(mode=0o700, parents=False, exist_ok=False)
    images = {}
    for filename, expected in EXPECTED.items():
        source = BUILD / "build" / filename
        if digest(source) != expected:
            raise ValueError("Untrusted .458 full build artifact: " + filename)
        output = DEST / filename
        with source.open("rb") as origin, output.open("xb") as target:
            shutil.copyfileobj(origin, target, 1024 * 1024)
            target.flush()
            os.fsync(target.fileno())
        if digest(output) != expected:
            raise ValueError("Frozen .458 image changed: " + filename)
        output.chmod(0o400)
        images[filename] = {"sha256": expected, "bytes": output.stat().st_size}
    return images


def main() -> None:
    """Make verifiable development binaries; never deploy or authorize OTA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=DEST)
    args = parser.parse_args()
    if args.destination.resolve() != DEST or DEST.exists():
        parser.error("Destination must be the new canonical .458 frozen directory")
    pins = pin_input_sources()
    images = freeze_images()
    report = {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "FROZEN458_FULL_XTENSA_BUILD_PASS_RELEASE_NO_GO",
        "candidate": "0.115.458-dev",
        "esphome_version": "2026.11.0",
        "esp_idf_version": "5.5.6",
        "lvgl_version": "9.6.0",
        "source_pins": pins,
        "source_pin_count": len(pins),
        "images": images,
        "prior453_source_closure_sha256": digest(PRIOR),
        "qr423_original_graph_recovered": False,
        "device_version_last_read": "0.115.441-dev",
        "lcd_sht45_gt911_ct_accepted": False,
        "owner_approval_for_exact_458_sha": False,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }
    output = DEST / "build-evidence.json"
    with output.open("x") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    output.chmod(0o400)
    logger.info("FROZEN458=PASS source_pins={} images={} evidence_sha256={} "
                "release=NO_GO ota=0", len(pins), len(images), digest(output))


if __name__ == "__main__":
    main()
