#!/usr/bin/env python3
"""Reject fake .451 release claims and tampered source or image receipts."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/review433-exact451-software-gate.py"
STAGE = ROOT / "artifacts/review433-pro3em-phase-quality451-20261119"


def load():
    """Import the exact-release software gate without writing a receipt."""
    spec = importlib.util.spec_from_file_location("exact451", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(operation) -> int:
    """Demand that a false build or approval receipt fails closed."""
    try:
        operation()
    except (ValueError, KeyError, TypeError, AssertionError):
        return 1
    raise AssertionError("False .451 release evidence was accepted")


def reject_contract(gate, source: dict) -> int:
    """Detect falsified physical owner, CT, version or QR423 conditions."""
    cases = (
        ("candidate", "0.115.450-dev"),
        ("owner_approved", True),
        ("physical_owner_visual_approved", True),
        ("ct_calibration_qualified", True),
        ("historical_qr423_ninja_original_reproduced", True),
        ("device_builder_switched", True),
        ("ota_attempts", 1),
        ("release_go", True),
        ("source_pin_count", 608),
    )
    count = 0
    for name, value in cases:
        changed = deepcopy(source)
        changed[name] = value
        count += reject(lambda data=changed: gate.check_contract(data))
    return count


def reject_images(gate, source: dict) -> int:
    """Prevent substituting OTA, factory and ELF image metadata."""
    count = 0
    cases = (
        ("ota.bin", "sha256", "f" * 64),
        ("factory.bin", "size_bytes", 1),
        ("elf", "path", "artifacts/other-release/firmware.elf"),
    )
    for name, key, value in cases:
        changed = deepcopy(source)
        changed["images"][name][key] = value
        count += reject(lambda data=changed: gate.check_images(data))
    return count


def reject_sources(gate, source: dict) -> int:
    """Never rebind .451 to different source or previous firmware."""
    corrupted = deepcopy(source)
    key = next(iter(corrupted["source_pins"]))
    corrupted["source_pins"][key] = "0" * 64
    count = reject(lambda: gate.check_sources(corrupted))
    for name in ("config_sha256", "frozen450_source_sha256"):
        modified = deepcopy(source)
        modified[name] = "0" * 64
        count += reject(lambda data=modified: gate.check_sources(data))
    return count


def generated_integrity(gate, source: dict) -> None:
    """Check generated Xtensa code contains new voltage warning logic."""
    path = ROOT / ("firmware/.esphome/.esphome/build/"
                   "usp-pro3em-phase-quality-preview-0-115-451/src/main.cpp")
    text = path.read_text()
    if (text.count("usp_pro3em_phase_quality_451::marker(") < 3
            or "usp_pro3em_phase_quality_451::outside_normal_voltage(" not in text):
        raise ValueError("Generated main.cpp omitted the three-phase fix")
    if source["candidate"] != "0.115.451-dev":
        raise ValueError("Generated code checked against wrong candidate")


def main() -> None:
    """Audit immutable .451 build without new firmware or device contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load()
    saved = json.loads((STAGE / "exact451-software-gate.json").read_text())
    current = gate.collect()
    for field in ("status", "source_pins_verified",
                  "images_sha256", "release_blockers", "release_go"):
        if saved[field] != current[field]:
            raise ValueError("Exact .451 software receipt has changed")
    evidence = gate.read(gate.MANIFEST)
    generated_integrity(gate, evidence)
    count = reject_contract(gate, evidence)
    count += reject_images(gate, evidence)
    count += reject_sources(gate, evidence)
    assert count == 15
    logger.info("EXACT451_GATE_NATIVE=PASS files=609 "
                "mutations={} hardware_release=NO_GO ota=0", count)


if __name__ == "__main__":
    main()
