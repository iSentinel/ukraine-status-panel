#!/usr/bin/env python3
"""Attest exact ESPHome 2026.11.0 .451 image; never authorize OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "artifacts/review433-pro3em-phase-quality451-20261119"
MANIFEST = STAGE / "frozen-451/build-evidence.json"
MANIFEST_PIN = "2232318880de76c6b540f9275172fc496254cf769bf5ce2d8bed74b86e3e58dd"
IMAGE_PINS = {
    "ota.bin": "661c69e5388bfab90f21ff2d39ac0f8e3e1fa657b1d04103f7a262d90b33ebec",
    "factory.bin": "658a97e7445eafec519a62eb212017a039c354cc0faaa9b94147038d66d226b4",
    "elf": "3c3b5cf4fd04b72a25331b56963ccb3b73abd717b23f384429aa674048018e5c",
}


def digest(path: Path) -> str:
    """Hash the exact bytes using bounded memory."""
    hasher = sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(piece)
    return hasher.hexdigest()


def read(path: Path) -> dict:
    """Reject symlinked or non-dictionary evidence."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing or unsafe receipt: {path}")
    value = json.loads(path.read_text())
    if type(value) is not dict:
        raise ValueError("Invalid receipt root")
    return value


def check_contract(data: dict) -> None:
    """Retain hardware NO_GO, original QR423 blocker and exact candidate."""
    contract = {
        "status": "FULL_XTENSA_BUILD_PASS_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.451-dev",
        "esphome_version": "2026.11.0",
        "lvgl_version": "9.6.0",
        "esp_idf_version": "5.5.6",
        "build_config_hash": "0x95eb5bed",
        "source_pin_count": 609,
        "compile_attempts": 1,
        "successful_compile_count": 1,
        "historical_qr423_ninja_original_reproduced": False,
        "installed_physical_version_last_verified": "0.115.441-dev",
        "owner_approved": False,
        "physical_owner_visual_approved": False,
        "ct_calibration_qualified": False,
        "device_builder_switched": False,
        "device_writes": 0,
        "ota_attempts": 0,
        "release_go": False,
    }
    for name, value in contract.items():
        if data.get(name) != value:
            raise ValueError("Untrusted .451 release contract: " + name)


def check_sources(data: dict) -> int:
    """Rehash all pinned .450 inputs and the new .451 helper plus YAML."""
    pins = data["source_pins"]
    if len(pins) != 609 or (
        "include/usp_pro3em_phase_quality_451.h" not in pins
    ):
        raise ValueError("Invalid .451 input count or missing helper")
    for name, expected in pins.items():
        path = ROOT / name
        if (path.is_symlink() or not path.is_file()
                or not path.resolve().is_relative_to(ROOT)
                or digest(path) != expected):
            raise ValueError("Source changed: " + name)
    config = ROOT / ("firmware/ukraine-status-panel-pro3em-phase-"
                     "quality-preview-0.115.451-dev.yaml")
    if digest(config) != data["config_sha256"]:
        raise ValueError("Unpinned .451 YAML input")
    previous = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
                       "lvgl96-preview-0.115.450-dev.yaml")
    if digest(previous) != data["frozen450_source_sha256"]:
        raise ValueError("Frozen .450 source was unexpectedly modified")
    return len(pins)


def check_images(data: dict) -> None:
    """Verify only original frozen OTA/factory/ELF for this .451 build."""
    if set(data["images"]) != set(IMAGE_PINS):
        raise ValueError("Incomplete or substituted .451 images")
    for name, expected in IMAGE_PINS.items():
        item = data["images"][name]
        path = STAGE / "frozen-451" / ("firmware." + name)
        if (item["path"] != str(path.relative_to(ROOT))
                or item["sha256"] != expected
                or not path.is_file() or path.is_symlink()
                or path.stat().st_size != item["size_bytes"]
                or digest(path) != expected):
            raise ValueError("Frozen .451 image changed: " + name)


def collect() -> dict:
    """Read all software proofs and issue a non-release audit."""
    manifest = read(MANIFEST)
    if digest(MANIFEST) != MANIFEST_PIN:
        raise ValueError("Exact .451 manifest changed")
    check_contract(manifest)
    number = check_sources(manifest)
    check_images(manifest)
    log = STAGE / "build.private.log"
    if (digest(log) != manifest["compile_log_sha256"]
            or "INFO Successfully compiled program." not in log.read_text()):
        raise ValueError("Missing or different full compile proof")
    original = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"
    previous = read(original / "frozen-450/build-evidence.json")
    if previous["config_sha256"] != manifest["frozen450_source_sha256"]:
        raise ValueError("Different source epoch used as .450 baseline")
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "EXACT451_SOFTWARE_ATTESTED_PHYSICAL_RELEASE_NO_GO",
        "candidate": manifest["candidate"],
        "source_pins_verified": number,
        "images_sha256": dict(IMAGE_PINS),
        "manifest_sha256": MANIFEST_PIN,
        "release_blockers": [
            "QR423_ORIGINAL_NINJA_PROVENANCE_MISSING",
            "R43308_LCD_FRAME_AND_VISUAL_EVIDENCE_MISSING",
            "R43315_SHT45_NOT_DETECTED",
            "R43316_PHYSICAL_TOUCH_NOT_ACCEPTED",
            "SHELLY_CT_CALIBRATION_NOT_ACCEPTED",
            "EXACT451_OWNER_APPROVAL_NOT_GRANTED",
        ],
        "hardware_tests_performed": 0,
        "ota_attempts": 0,
        "release_go": False,
    }


def main() -> None:
    """Write one immutable software-only receipt with normal CLI help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collect()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and parent must exist")
    with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    logger.info("EXACT451_GATE={} inputs={} blockers={} ota=0",
                report["status"], report["source_pins_verified"],
                len(report["release_blockers"]))


if __name__ == "__main__":
    main()
