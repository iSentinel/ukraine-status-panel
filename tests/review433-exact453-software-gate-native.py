#!/usr/bin/env python3
"""Reject forged .453 approval and altered OTA or calendar source pins."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/review433-exact453-software-gate.py"
STAGE = ROOT / "artifacts/review433-outage-date453-20261119"


def checker():
    """Load independent source-and-image gate without running its CLI."""
    spec = importlib.util.spec_from_file_location("exact453_gate", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(action) -> int:
    """Require the exact .453 verifier to fail closed."""
    try:
        action()
    except (ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Unsafe firmware .453 claim was accepted")


def contract_mutations(gate, original: dict) -> int:
    """Reject false physical acceptance, software epoch and version."""
    changes = (
        ("candidate", "0.115.452-dev"),
        ("source_pin_count", 617),
        ("exact_owner_approval", True),
        ("qr423_original_ninja_available", True),
        ("lcd_hardware_approved", True),
        ("sht45_detected", True),
        ("touch_hardware_approved", True),
        ("ct_calibration_approved", True),
        ("release_go", True),
        ("ota_attempts", 1),
        ("uart_open_attempts", 1),
        ("device_builder_switched", True),
    )
    count = 0
    for field, value in changes:
        fake = deepcopy(original)
        fake[field] = value
        count += reject(lambda document=fake: gate.contract(document))
    return count


def image_mutations(gate, original: dict) -> int:
    """Reject another candidate's OTA, factory and ELF metadata."""
    changes = (
        ("ota.bin", "sha256", "0" * 64),
        ("factory.bin", "size_bytes", 123),
        ("elf", "path", "artifacts/fake/firmware.elf"),
    )
    count = 0
    for name, field, value in changes:
        fake = deepcopy(original)
        fake["images"][name][field] = value
        count += reject(lambda document=fake: gate.images(document))
    return count


def source_mutations(gate, original: dict) -> int:
    """Reject changed overlay source and the two adjacent YAML versions."""
    key = "migrations/outage-date453/components/usp_outage/outage_client.cpp"
    fake = deepcopy(original)
    fake["source_pins"][key] = "0" * 64
    count = reject(lambda: gate.sources(fake))
    wrong = deepcopy(original)
    wrong["config_sha256"] = "0" * 64
    count += reject(lambda: gate.sources(wrong))
    wrong = deepcopy(original)
    wrong["source_pin_count"] = 617
    count += reject(lambda: gate.contract(wrong))
    return count


def main() -> None:
    """Confirm frozen receipt and 18 intentional software evidence failures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = checker()
    original = gate.read(gate.MANIFEST)
    saved = json.loads((STAGE / "exact453-software-gate.json").read_text())
    valid = gate.collect()
    for field in ("status", "source_pins_verified",
                  "images_sha256", "release_blockers", "release_go"):
        if saved[field] != valid[field]:
            raise ValueError("Frozen .453 attestation changed")
    count = contract_mutations(gate, original)
    count += image_mutations(gate, original)
    count += source_mutations(gate, original)
    assert count == 18, count
    logger.info("EXACT453_NATIVE=PASS pins=618 "
                "mutations={} release=NO_GO ota=0", count)


if __name__ == "__main__":
    main()
