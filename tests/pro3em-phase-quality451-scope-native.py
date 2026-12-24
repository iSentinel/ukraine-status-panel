#!/usr/bin/env python3
"""Prove the .451 preview has only approved low-phase indicator changes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
OLD = FIRMWARE / "ukraine-status-panel-pro3em-warning-lvgl96-preview-0.115.450-dev.yaml"
NEW = FIRMWARE / "ukraine-status-panel-pro3em-phase-quality-preview-0.115.451-dev.yaml"
HEADER = ROOT / "include/usp_pro3em_phase_quality_451.h"
RECEIPT = ROOT / ("artifacts/review433-pro3em-phase-quality451-20261119/"
                  "build-intent.json")


def replace_once(source: str, old: str, new: str) -> str:
    """Reject edits that changed multiplicity or moved expected anchors."""
    if source.count(old) != 1:
        raise ValueError("Exact .450 source anchor changed")
    return source.replace(old, new)


def expected_candidate() -> str:
    """Rebuild the authorized preview by deterministic, bounded changes."""
    source = OLD.read_text()
    changes = (
        ('  firmware_version: "0.115.450-dev"',
         '  firmware_version: "0.115.451-dev"'),
        ('  build_path: .esphome/build/usp-pro3em-esphome2026-11-lvgl96-preview-0-115-450',
         '  build_path: .esphome/build/usp-pro3em-phase-quality-preview-0-115-451'),
        ('    - include/usp_pro3em_health_448.h',
         '    - include/usp_pro3em_health_448.h\n'
         '    - include/usp_pro3em_phase_quality_451.h'),
        ('        if (sample.channels[index].warning)\n'
         '          status.warning_mask |= static_cast<uint8_t>(1U << index);',
         '        if (sample.channels[index].warning ||\n'
         '            usp_pro3em_phase_quality_451::outside_normal_voltage(\n'
         '                sample.channels[index].valid, sample.channels[index].voltage))\n'
         '          status.warning_mask |= static_cast<uint8_t>(1U << index);'),
    )
    for before, after in changes:
        source = replace_once(source, before, after)
    for index in range(3):
        old = f'shelly.channels[{index}].warning ? "!" : ""'
        new = (
            "usp_pro3em_phase_quality_451::marker("
            f"shelly.channels[{index}].valid, "
            f"shelly.channels[{index}].meter_error, "
            f"shelly.channels[{index}].warning, "
            f"shelly.channels[{index}].voltage)"
        )
        source = replace_once(source, old, new)
    return source


def check() -> None:
    """Bind all affected files to pre-build SHA pins."""
    receipt = json.loads(RECEIPT.read_text())
    for file, expected in receipt["source_pins"].items():
        path = ROOT / file
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Input changed after build intent: " + file)
    if expected_candidate() != NEW.read_text():
        raise ValueError("Preview .451 contains unrelated YAML changes")
    if receipt["candidate"] != "0.115.451-dev" or receipt["release_go"]:
        raise ValueError("Unexpected .451 candidate authorization")
    if len(receipt["source_pins"]) != 3 or not HEADER.is_file():
        raise ValueError("Phase helper/input intent is missing")


def main() -> None:
    """Validate the exact isolated diff without touching the ESP32 panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()
    logger.info("PHASE_QUALITY451_SCOPE=PASS exactly_7_source_edits "
                "source_SHA_pinned=3 frozen450_unchanged=1 ota=0")


if __name__ == "__main__":
    main()
