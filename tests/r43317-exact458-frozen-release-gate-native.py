#!/usr/bin/env python3
"""Attest fully compiled exact .458 images and fail closed on release approval."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-r43312-room-palette458-20261120"
FROZEN = BASE / "frozen-458"
MANIFEST = FROZEN / "build-evidence-v2.json"
MANIFEST_SHA = "b877cd025f71f828069b283515fcb10f54346dc0c7983cdef7953a11ce092c7a"
ORIGINAL_SHA = "3380a40a0403ac434d7193f1340b4a6aec0c531bfc8aa40552598f1152e30fa9"
COMPILED = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-room-palette-pilot-preview-0-115-458/src")
IMAGES = {
    "firmware.elf": "25cffb66fd7b7e2c01e397f38c8d51ad571b5cd111acab7138dff0260063c359",
    "firmware.ota.bin": "ae327ba3849b3e5a5f402a9194ab7655301b52c1cccfe02e9d69fb1cf0dc972d",
    "firmware.factory.bin": "d5df1882a4305e29fdfacfa814810a7afeda3eccfc1587bf0fca33f9d6dc6a72",
    "compile_commands.json": "d2511763a8ac499cbd6af3fdf19711a39eccfd84d334b35d03f672ee6f3a0b71",
}
CONFIG = "firmware/ukraine-status-panel-room-palette-pilot-preview-0.115.458-dev.yaml"


def digest(path: Path) -> str:
    """Attest image/source bytes independently of the manifest contents."""
    checksum = sha256()
    with path.open("rb") as file:
        for part in iter(lambda: file.read(1024 * 1024), b""):
            checksum.update(part)
    return checksum.hexdigest()


def load() -> dict:
    """Require exact immutable full build evidence, not old syntax-only proof."""
    if digest(MANIFEST) != MANIFEST_SHA:
        raise ValueError("Frozen full build v2 manifest is not the accepted SHA")
    earlier = FROZEN / "build-evidence.json"
    if digest(earlier) != ORIGINAL_SHA:
        raise ValueError("Original frozen binary provenance changed")
    return json.loads(MANIFEST.read_text())


def contract(report: dict) -> None:
    """Keep historical QR423 and all real-device/approval gates as NO_GO."""
    if report["source_pin_count"] != 629 or len(report["source_pins"]) != 629:
        raise ValueError("Original plus overridden source closure incomplete")
    if len(report["extra_override_source_pins"]) != 6:
        raise ValueError("Current PowerView override provenance missing")
    if report["source_pins"][CONFIG] != (
            "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a"):
        raise ValueError("Wrong candidate firmware YAML")
    if report["source_pins"]["generated/src/main.cpp"] != (
            "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7"):
        raise ValueError("Wrong actually compiled main.cpp proof")
    if any(report[key] for key in (
            "qr423_original_graph_recovered", "release_go",
            "ota_attempts", "device_writes",
            "owner_approval_for_exact_458_sha", "lcd_sht45_gt911_ct_accepted")):
        raise ValueError("Manufactured physical or owner release authority")
    if report["device_version_last_read"] != "0.115.441-dev":
        raise ValueError("Installed physical panel version was misrepresented")
    for name, expected in IMAGES.items():
        if report["images"][name]["sha256"] != expected:
            raise ValueError("Wrong frozen image SHA: " + name)


def image_and_source_files(report: dict) -> None:
    """Validate every source plus four immutable outputs on disk."""
    for filename, expected in report["source_pins"].items():
        path = COMPILED / "main.cpp" if filename == "generated/src/main.cpp" else ROOT / filename
        if digest(path) != expected:
            raise ValueError("Exact full build source drift: " + filename)
    for filename, expected in IMAGES.items():
        image = FROZEN / filename
        if digest(image) != expected:
            raise ValueError("Frozen firmware bytes differ: " + filename)
        if image.stat().st_size != report["images"][filename]["bytes"]:
            raise ValueError("Frozen image metadata inconsistent")


def image_format() -> None:
    """Verify actual ESP32-S3 OTA header, checksum and image hash."""
    command = ["/opt/esphome-2026.11.0/bin/python", "-m", "esptool",
               "image-info", str(FROZEN / "firmware.ota.bin")]
    result = subprocess.run(command, text=True, capture_output=True, timeout=35)
    output = result.stdout + result.stderr
    if result.returncode or "ESP32-S3" not in output:
        raise ValueError("Compiled image is not a valid ESP32-S3 binary")
    if "Checksum:" not in output or "Validation hash:" not in output:
        raise ValueError("ESP32-S3 image checksum metadata unavailable")
    if output.count("(valid)") < 2:
        raise ValueError("Compiled image checksum/validation hash invalid")


def reject_mutations(report: dict) -> int:
    """Ensure ten malicious approvals or substituted source hashes fail."""
    mutations = (
        ("qr423_original_graph_recovered", True),
        ("release_go", True),
        ("ota_attempts", 1),
        ("device_writes", 1),
        ("owner_approval_for_exact_458_sha", True),
        ("lcd_sht45_gt911_ct_accepted", True),
        ("device_version_last_read", "0.115.458-dev"),
        ("source_pin_count", 628),
    )
    rejected = 0
    for key, value in mutations:
        forged = deepcopy(report)
        forged[key] = value
        try:
            contract(forged)
        except ValueError:
            rejected += 1
    for filename, item in ((CONFIG, "source_pins"),
                           ("firmware.ota.bin", "images")):
        forged = deepcopy(report)
        if item == "source_pins":
            forged[item][filename] = "0" * 64
        else:
            forged[item][filename]["sha256"] = "0" * 64
        try:
            contract(forged)
        except ValueError:
            rejected += 1
    return rejected


def main() -> None:
    """Save optional offline release NO_GO QA; no API, UART or OTA calls."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and (args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Receipt must be new in existing directory")
    evidence = load()
    contract(evidence)
    image_and_source_files(evidence)
    image_format()
    count = reject_mutations(evidence)
    if count != 10:
        raise ValueError("Exact .458 release mutants were not all rejected")
    result = {
        "status": "EXACT458_FROZEN_FULL_BUILD_SHA_PASS_RELEASE_NO_GO",
        "manifest_v2_sha256": MANIFEST_SHA,
        "source_pins_checked": 629,
        "images_checked": len(IMAGES),
        "esp32s3_image_checksum_and_validation_hash": True,
        "negative_mutations_rejected": count,
        "historical_qr423_graph_recovered": False,
        "physical_owner_approved": False,
        "ota_attempts": 0,
        "release_go": False,
    }
    if args.output:
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT |
                              os.O_EXCL, 0o600), "w") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    logger.info("R43317_FROZEN458=PASS source_pins=629 images=4 "
                "mutations=10 release=NO_GO ota=0")


if __name__ == "__main__":
    main()
