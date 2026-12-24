#!/usr/bin/env python3
"""Verify frozen .453 firmware and source; never authorize physical OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "artifacts/review433-outage-date453-20261119"
MANIFEST = STAGE / "frozen-453/build-evidence.json"
MANIFEST_PIN = "45d39e28784077ff35f72abd07305330be8469e2c72b152ea7653b8178f32c39"
IMAGE_PINS = {
    "ota.bin": "52ebb7f51493b19377e4509c09a4e4a05ded8e6e39c71d761d52fa7d1d0ed576",
    "factory.bin": "3e65183ca25c8e83305f2acc04b6f7b207950f6872229641e87a9f4a87187018",
    "elf": "c6e25579312284f22ebae99a462e169248e3d09832f89ad89c9248e1915bdfe8",
}
BLOCKERS = (
    "ORIGINAL_QR423_NINJA_PROVENANCE_MISSING",
    "LCD_DMA_UART_FRAME_AND_OWNER_VISUAL_NOT_ACCEPTED",
    "SHT45_I2C_0X44_NOT_DETECTED",
    "PHYSICAL_TOUCH_NOT_ACCEPTED",
    "SHELLY_CT_DIRECTION_CALIBRATION_NOT_APPROVED",
    "EXACT453_OWNER_APPROVAL_MISSING",
)


def digest(path: Path) -> str:
    """Read hashes in chunks without loading the ELF into memory."""
    hasher = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def read(path: Path) -> dict:
    """Reject unsafe symlinks and non-dictionary receipts."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe receipt: " + str(path))
    value = json.loads(path.read_text())
    if type(value) is not dict:
        raise ValueError("Invalid receipt root")
    return value


def contract(data: dict) -> None:
    """Retain every physical gate and the exact compiled .453 version."""
    expected = {
        "status": "XTENSA_453_FULL_COMPILE_PASS_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.453-dev", "esphome_version": "2026.11.0",
        "lvgl_version": "9.6.0", "esp_idf_version": "5.5.6",
        "config_hash": "0x74d362ab", "source_pin_count": 618,
        "physical_last_verified": "0.115.441-dev",
        "qr423_original_ninja_available": False,
        "lcd_hardware_approved": False, "sht45_detected": False,
        "touch_hardware_approved": False, "ct_calibration_approved": False,
        "exact_owner_approval": False, "uart_open_attempts": 0,
        "ota_attempts": 0, "device_builder_switched": False,
        "prior_452_source_unchanged": True,
        "previous_452_images_unchanged": True, "release_go": False,
    }
    for name, value in expected.items():
        if data.get(name) != value:
            raise ValueError("Untrusted .453 contract: " + name)


def sources(data: dict) -> int:
    """Pin all previous inputs plus isolated .453 date overlay files."""
    pinned = data["source_pins"]
    if len(pinned) != 618 or (
            "migrations/outage-date453/components/usp_outage/outage_client.cpp"
            not in pinned):
        raise ValueError("Incomplete .453 source inventory")
    for name, expected in pinned.items():
        path = ROOT / name
        if (path.is_symlink() or not path.is_file()
                or not path.resolve().is_relative_to(ROOT)
                or digest(path) != expected):
            raise ValueError("Source drift: " + name)
    config = ROOT / ("firmware/ukraine-status-panel-outage-date-"
                     "safe-preview-0.115.453-dev.yaml")
    if digest(config) != data["config_sha256"]:
        raise ValueError("Current .453 YAML is unpinned")
    return len(pinned)


def images(data: dict) -> None:
    """Prevent cross-version substitution of OTA/factory/ELF artifacts."""
    if set(data["images"]) != set(IMAGE_PINS):
        raise ValueError("Unexpected image inventory")
    for key, expected in IMAGE_PINS.items():
        path = STAGE / "frozen-453" / ("firmware." + key)
        item = data["images"][key]
        if (item["path"] != str(path.relative_to(ROOT))
                or item["sha256"] != expected
                or path.is_symlink() or not path.is_file()
                or path.stat().st_size != item["size_bytes"]
                or digest(path) != expected):
            raise ValueError("Cross-version image substitution: " + key)


def build(data: dict) -> None:
    """Check compiled overlay and previous .452 source/image manifest."""
    path = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-outage-date-safe-preview-0-115-453/src/"
                   "esphome/components/usp_outage/outage_client.cpp")
    if digest(path) != data["compiled_overlay_sha256"]:
        raise ValueError("Xtensa compiled the wrong outage component")
    if "if (date_chars != 10) return false;" not in path.read_text():
        raise ValueError("Calendar validation missing from compiled C++")
    log = STAGE / "build.private.log"
    if (digest(log) != data["compile_log_sha256"]
            or "INFO Successfully compiled program." not in log.read_text()):
        raise ValueError("Missing successful Xtensa build")
    previous = ROOT / ("artifacts/review433-region-watch452-20261119/"
                       "frozen-452/build-evidence.json")
    if digest(previous) != data["previous_452_manifest_sha256"]:
        raise ValueError("Previous .452 release evidence changed")


def collect() -> dict:
    """Attest exact software without contacting the physical panel."""
    data = read(MANIFEST)
    if digest(MANIFEST) != MANIFEST_PIN:
        raise ValueError("Pinned .453 manifest changed")
    contract(data)
    count = sources(data)
    images(data)
    build(data)
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "EXACT453_SOFTWARE_ATTESTED_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.453-dev", "source_pins_verified": count,
        "manifest_sha256": MANIFEST_PIN,
        "images_sha256": dict(IMAGE_PINS),
        "release_blockers": list(BLOCKERS),
        "hardware_tests_performed": 0, "device_writes": 0,
        "ota_attempts": 0, "release_go": False,
    }


def main() -> None:
    """Write a new software-only receipt and support --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = collect()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and parent must exist")
    with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        json.dump(output, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    logger.info("EXACT453_SOFTWARE=PASS pins={} blockers={} ota=0",
                output["source_pins_verified"], len(output["release_blockers"]))


if __name__ == "__main__":
    main()
