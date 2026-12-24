#!/usr/bin/env python3
"""Attest the exact .450 software image without granting a hardware release."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"
FROZEN = BASE / "frozen-450"
BUILD_PIN = "d2c7dd4432d5fbd0c1f17852ae78f900a0d8ef790d2ed2ea3024e6262f7d6ac4"
IMAGE_PINS = {
    "ota.bin": "0dcf378793670c9fda759fff8b9de71edf221ead6a0282c0e5939e9aeb86a288",
    "factory.bin": "25420f8e663a6e655d4b51d0e37157923fd2f5393080c2ea5c6a54643cb196b5",
    "elf": "e4dd9648bb54cbc2403fc11b3474a02ad3c48bf53b7e2efcf5bb5576fb94ebfe",
}
QR423_TESTS = {
    "firmware-423-ninja-header-index-native.py",
    "firmware-423-ninja-header-current-hashes-native.py",
}


def digest(path: Path) -> str:
    """Hash exact contents without modifying a source or binary."""
    result = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def read(path: Path) -> dict:
    """Reject missing, symlinked or nonobject evidence documents."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or unsafe evidence: {path}")
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"Invalid evidence root: {path}")
    return value


def check_build(data: dict) -> None:
    """Require only the exact frozen .450 preview software status."""
    required = {
        "status": "FULL_BUILD_PASS_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.450-dev",
        "esphome_version": "2026.11.0",
        "lvgl_version": "9.6.0",
        "esp_idf_version": "5.5.6",
        "physical_last_verified": "0.115.441-dev",
        "hardware_release_go": False,
        "owner_approved": False,
        "ota_attempts": 0,
        "device_builder_switched": False,
        "successful_compile_count": 1,
    }
    if any(data.get(key) != value for key, value in required.items()):
        raise ValueError("Wrong build or unsafe .450 release claim")
    if data.get("source_pin_count") != 608:
        raise ValueError("Source pin inventory is incomplete")


def check_sources(data: dict) -> int:
    """Pin candidate YAML and every source to the original .450 build."""
    yaml = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
                   "lvgl96-preview-0.115.450-dev.yaml")
    if digest(yaml) != data["config_sha256"]:
        raise ValueError("Candidate .450 YAML SHA mismatch")
    for filename, expected in data["file_pins"].items():
        path = ROOT / filename
        if (not path.is_file() or path.is_symlink()
                or not path.resolve().is_relative_to(ROOT)):
            raise ValueError(f"Unsafe source path: {filename}")
        if digest(path) != expected:
            raise ValueError(f"Candidate .450 source changed: {filename}")
    return len(data["file_pins"])


def check_images(data: dict) -> None:
    """Forbid another candidate's image, including .443 and .449."""
    if set(data["images"]) != set(IMAGE_PINS):
        raise ValueError("Candidate .450 images are missing or substituted")
    for suffix, expected in IMAGE_PINS.items():
        item = data["images"][suffix]
        path = FROZEN / ("firmware." + suffix)
        if Path(item["path"]) != path.relative_to(ROOT):
            raise ValueError("Image path does not identify frozen .450")
        if (item["sha256"] != expected or not path.is_file()
                or path.is_symlink() or item["size_bytes"] != path.stat().st_size
                or digest(path) != expected):
            raise ValueError(f"Frozen .450 {suffix} changed")


def check_qa(data: dict) -> None:
    """Require five recovered suites and retain QR423 FAIL evidence."""
    if (data["qualified_host_passes"] != 474
            or data["original_segmentation"] !=
            {"total": 476, "pass": 469, "fail": 7}
            or set(data["unresolved_segment_failures"]) != QR423_TESTS
            or data["all_runner_pass"] is not False
            or data["release_go"] is not False):
        raise ValueError("Host QA claims a false full regression PASS")
    if (len(data["five_rechecked"]) != 5
            or any(item["status"] != "PASS" for item in data["five_rechecked"])):
        raise ValueError("Recovered host tests have not all passed")
    if data["frozen_450_build_receipt_sha256"] != BUILD_PIN:
        raise ValueError("QA references the wrong build receipt")


def check_physical(panel: dict, sht: dict, lcd: dict, qr: dict) -> None:
    """Preserve unapproved physical LCD, sensor and historical blockers."""
    if panel["version"] != "0.115.441-dev" or sht["version"] != panel["version"]:
        raise ValueError("Physical version is not the saved .441 readback")
    if sht["values"]["SHT4x Status"] != "NOT DETECTED" or sht["qualified"]:
        raise ValueError("Unexpected physical SHT45 qualification")
    if (lcd["status"] != "READONLY_CAPTURE_PASS_PHYSICAL_VISUAL_NO_GO"
            or lcd["hardware_owner_visual_approval"] is not False
            or len(lcd["missing"]) != 5 or lcd["release_go"] is not False):
        raise ValueError("LCD visual gate was incorrectly passed")
    if (qr["status"] != "QR423_ORIGINAL_GRAPH_NOT_REPRODUCED_RELEASE_NO_GO"
            or len(qr["generated_cpp_mismatches"]) != 6
            or qr["original_ninja_index_available"]
            or qr["release_go"] is not False):
        raise ValueError("Original QR423 provenance was waived")


def collect() -> dict:
    """Generate a source-bound NO_GO receipt without using the device."""
    paths = {
        "build": FROZEN / "build-evidence.json",
        "qa": BASE / "five-corrected-host-gates.json",
        "panel": BASE / "panel-after-450-readonly.json",
        "sht": BASE / "panel-sht-after-450-readonly.json",
        "lcd": BASE / "r43308-fresh-capture-conclusion.json",
        "qr423": BASE / "qr423-historic-gap-forensics.json",
    }
    evidence = {name: read(path) for name, path in paths.items()}
    if digest(paths["build"]) != BUILD_PIN:
        raise ValueError("Frozen .450 build evidence replaced")
    check_build(evidence["build"])
    source_count = check_sources(evidence["build"])
    check_images(evidence["build"])
    check_qa(evidence["qa"])
    check_physical(*(evidence[name] for name in ("panel", "sht", "lcd", "qr423")))
    return make_report(paths, evidence, source_count)


def make_report(paths: dict, evidence: dict, count: int) -> dict:
    """Explicitly refuse physical acceptance on this software-only gate."""
    return {
        "time": datetime.now().astimezone().isoformat(),
        "stage": "R433-17-EXACT450-PREVIEW-RELEASE-GATE",
        "status": "EXACT450_SHA_PASS_PHYSICAL_RELEASE_NO_GO",
        "candidate": "0.115.450-dev", "esphome": "2026.11.0",
        "lvgl": "9.6.0", "source_pins_verified": count,
        "images": {name: IMAGE_PINS[name] for name in IMAGE_PINS},
        "evidence_sha256": {name: digest(path) for name, path in paths.items()},
        "host_qa": "474_OF_476_PLUS_QR423_COMPILER_GRAPH_FAIL",
        "panel_version_last_readonly": evidence["panel"]["version"],
        "blocked": [
            "QR423_ORIGINAL_COMPILER_AND_NINJA_GRAPH_NOT_REPRODUCED",
            "R43308_DMA_FLICKER_OWNER_VISUAL_AND_FRAME_TRACE_MISSING",
            "R43315_SHT45_NOT_DETECTED",
            "R43316_PHYSICAL_TOUCH_TRANSITIONS_OPEN",
            "SHELLY_PRO3EM_CT_CALIBRATION_PENDING",
            "EXACT450_OWNER_APPROVAL_MISSING",
        ],
        "physical_tests_executed": 0,
        "ota_attempts": 0,
        "device_builder_switched": False,
        "release_go": False,
    }


def main() -> None:
    """Write exclusive fail-closed evidence and expose normal CLI help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = collect()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Output already exists; original receipt is immutable")
    if not args.output.parent.is_dir():
        parser.error("Output parent must already exist")
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT |
                          os.O_EXCL, 0o600), "w") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    logger.info("EXACT450_GATE={} source_pins={} blockers={} ota=0",
                report["status"], report["source_pins_verified"],
                len(report["blocked"]))


if __name__ == "__main__":
    main()
