#!/usr/bin/env python3
"""Reject substituted .452 artifacts and forged QR423/physical acceptance."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/review433-exact452-software-gate.py"
STAGE = ROOT / "artifacts/review433-region-watch452-20261119"


def module():
    """Import the pinned full-build checker without invoking its CLI."""
    spec = importlib.util.spec_from_file_location("exact452_qa", SOURCE)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker


def reject(test) -> int:
    """Require one deliberately corrupted release receipt to fail."""
    try:
        test()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Unsafe .452 release record was accepted")


def contract_cases(checker, original: dict) -> int:
    """Reject wrong version, owner approval and false physical closure."""
    bad_values = (
        ("candidate", "0.115.451-dev"),
        ("owner_approved", True),
        ("hardware_frame_and_optical_accepted", True),
        ("historical_qr423_original_ninja_restored", True),
        ("sht45_detected", True),
        ("touch_accepted", True),
        ("ct_calibration_accepted", True),
        ("release_go", True),
        ("ota_attempts", 1),
        ("source_pin_count", 609),
        ("device_builder_switched", True),
    )
    found = 0
    for name, wrong in bad_values:
        changed = deepcopy(original)
        changed[name] = wrong
        found += reject(lambda data=changed: checker.check_contract(data))
    return found


def image_cases(checker, original: dict) -> int:
    """Reject OTA, factory or ELF path, size and hash substitution."""
    changes = (
        ("ota.bin", "sha256", "0" * 64),
        ("factory.bin", "size_bytes", 1),
        ("elf", "path", "artifacts/other/firmware.elf"),
    )
    found = 0
    for image, key, wrong in changes:
        changed = deepcopy(original)
        changed["images"][image][key] = wrong
        found += reject(lambda data=changed: checker.check_images(data))
    return found


def source_cases(checker, original: dict) -> int:
    """Reject changed new tracker, config and previous firmware source."""
    changed = deepcopy(original)
    changed["source_pins"]["include/usp_fullscreen_region_watch_452.h"] = "0" * 64
    found = reject(lambda: checker.check_sources(changed))
    for field in ("config_sha256", "prior_frozen451_source_sha256"):
        bad = deepcopy(original)
        bad[field] = "0" * 64
        found += reject(lambda data=bad: checker.check_sources(data))
    return found


def generated_source(original: dict) -> None:
    """Require the target build code to refer to the new bounded tracker."""
    path = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-region-watch-safe-preview-0-115-452/src/main.cpp")
    content = path.read_text()
    if ("usp_fullscreen_region_watch_452.h" not in content
            or "usp_fullscreen_region_watch::Tracker" not in content
            or "usp_pro3em_phase_quality_451::marker(" not in content):
        raise ValueError("Generated ESP32 C++ missing expected features")
    if original["candidate"] != "0.115.452-dev":
        raise ValueError("Wrong firmware candidate supplied")


def main() -> None:
    """Verify genuine build and reject seventeen source/approval mutations."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checker = module()
    original = checker.read(checker.MANIFEST)
    saved = json.loads((STAGE / "exact452-software-gate.json").read_text())
    valid = checker.collect()
    for name in ("status", "source_pins_verified", "images_sha256",
                 "release_blockers", "release_go"):
        if saved[name] != valid[name]:
            raise ValueError("Original software receipt has changed")
    generated_source(original)
    rejected = contract_cases(checker, original)
    rejected += image_cases(checker, original)
    rejected += source_cases(checker, original)
    assert rejected == 17
    logger.info("R43318_EXACT452_NATIVE=PASS pins=610 mutants={} "
                "physical_release=NO_GO ota=0", rejected)


if __name__ == "__main__":
    main()
