#!/usr/bin/env python3
"""Attest the exact .452 software build; hardware release stays NO_GO."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "artifacts/review433-region-watch452-20261119"
MANIFEST = STAGE / "frozen-452/build-evidence.json"
MANIFEST_SHA = "42fc5e89433f5b95d03641f3f203407b4be08cff591d03771327cb143259da29"
IMAGE_SHA = {
    "ota.bin": "7016857b8e05a93cb08a4d9f8eba59e9bf86e2fbbf76d17cea71975cbde78868",
    "factory.bin": "4f25fa34be496469a4f3c8003b93acb9b42edc17999a3ac6e4a31b4d89a7989b",
    "elf": "21bdefa73861cf1457584ce76514a1d1fba50e23d32b39549357bd84415b1621",
}


def digest(path: Path) -> str:
    """Hash even a large firmware ELF without excessive memory."""
    hasher = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def read(path: Path) -> dict:
    """Refuse missing, symlinked or non-object evidence receipts."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Unsafe receipt: {path}")
    value = json.loads(path.read_text())
    if type(value) is not dict:
        raise ValueError("Receipt is not an object")
    return value


def check_contract(data: dict) -> None:
    """Never promote software compile into QR423 or hardware acceptance."""
    required = {
        "status": "FULL_XTENSA_BUILD_PASS_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.452-dev",
        "esphome_version": "2026.11.0",
        "lvgl_version": "9.6.0",
        "esp_idf_version": "5.5.6",
        "build_config_hash": "0xda7bad25",
        "source_pin_count": 610,
        "historical_qr423_original_ninja_restored": False,
        "physical_last_verified": "0.115.441-dev",
        "hardware_frame_and_optical_accepted": False,
        "sht45_detected": False,
        "touch_accepted": False,
        "ct_calibration_accepted": False,
        "owner_approved": False,
        "device_builder_switched": False,
        "ota_attempts": 0,
        "release_go": False,
    }
    for name, expected in required.items():
        if data.get(name) != expected:
            raise ValueError("Invalid .452 release contract: " + name)


def check_sources(data: dict) -> int:
    """Verify the exact previous 609 pinned source files and new watcher."""
    pins = data["source_pins"]
    if len(pins) != 610 or (
        "include/usp_fullscreen_region_watch_452.h" not in pins
    ):
        raise ValueError("Incomplete source pin inventory")
    for name, expected in pins.items():
        file = ROOT / name
        if (not file.is_file() or file.is_symlink()
                or not file.resolve().is_relative_to(ROOT)
                or digest(file) != expected):
            raise ValueError("Source hash mismatch: " + name)
    config = ROOT / ("firmware/ukraine-status-panel-region-watch-"
                     "safe-preview-0.115.452-dev.yaml")
    old_config = ROOT / ("firmware/ukraine-status-panel-pro3em-phase-"
                         "quality-preview-0.115.451-dev.yaml")
    if digest(config) != data["config_sha256"]:
        raise ValueError("New .452 YAML changed after compilation")
    if digest(old_config) != data["prior_frozen451_source_sha256"]:
        raise ValueError("Frozen .451 source changed")
    return len(pins)


def check_images(data: dict) -> None:
    """Match exact OTA, factory, ELF bytes to independently captured pins."""
    if set(data["images"]) != set(IMAGE_SHA):
        raise ValueError("Incorrect .452 artifact inventory")
    for key, value in IMAGE_SHA.items():
        file = STAGE / "frozen-452" / ("firmware." + key)
        item = data["images"][key]
        if (item["path"] != str(file.relative_to(ROOT))
                or item["sha256"] != value
                or file.is_symlink() or not file.is_file()
                or file.stat().st_size != item["size_bytes"]
                or digest(file) != value):
            raise ValueError("Frozen .452 artifact substituted: " + key)


def collect() -> dict:
    """Verify pinned build chain but preserve every physical release blocker."""
    manifest = read(MANIFEST)
    if digest(MANIFEST) != MANIFEST_SHA:
        raise ValueError("Original .452 manifest SHA changed")
    check_contract(manifest)
    count = check_sources(manifest)
    check_images(manifest)
    log = STAGE / "build.private.log"
    if (digest(log) != manifest["compile_log_sha256"]
            or "INFO Successfully compiled program." not in log.read_text()):
        raise ValueError("Full Xtensa build proof missing or changed")
    prior = ROOT / ("artifacts/review433-pro3em-phase-quality451-20261119/"
                    "frozen-451/build-evidence.json")
    if digest(prior) != manifest["prior_frozen451_manifest_sha256"]:
        raise ValueError("Previously pinned .451 manifest has changed")
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "EXACT452_SOFTWARE_ATTESTED_PHYSICAL_RELEASE_NO_GO",
        "candidate": manifest["candidate"],
        "source_pins_verified": count,
        "manifest_sha256": MANIFEST_SHA,
        "images_sha256": dict(IMAGE_SHA),
        "release_blockers": [
            "QR423_ORIGINAL_NINJA_MISSING",
            "R43308_LCD_FRAME_UART_OWNER_VISUAL_MISSING",
            "R43315_SHT45_PHYSICAL_NOT_DETECTED",
            "R43316_TOUCH_PHYSICAL_NOT_ACCEPTED",
            "SHELLY_PRO3EM_CT_CALIBRATION_NOT_ACCEPTED",
            "EXACT452_OWNER_APPROVAL_NOT_GRANTED",
        ],
        "device_contact_attempts": 0,
        "ota_attempts": 0,
        "release_go": False,
    }


def main() -> None:
    """Write one new fail-closed attestation without any device access."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    evidence = collect()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new in an existing directory")
    with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    logger.info("R43318_EXACT452_GATE=PASS pins={} blockers={} ota=0",
                evidence["source_pins_verified"],
                len(evidence["release_blockers"]))


if __name__ == "__main__":
    main()
