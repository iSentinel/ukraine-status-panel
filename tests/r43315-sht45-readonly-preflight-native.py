#!/usr/bin/env python3
"""Reject incorrect SHT45 pins, I2C setup and fake physical detections."""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43315-sht45-readonly-preflight.py"
REPORT = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                 "20261119/r43315-sht45-source-readonly-preflight.json")


def load():
    """Import the safe preflight checker without running its CLI."""
    spec = importlib.util.spec_from_file_location("sht45preflight", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(operation) -> int:
    """Reject a mutated source or fabricated device state."""
    try:
        operation()
    except (ValueError, KeyError, TypeError, AssertionError):
        return 1
    raise AssertionError("Broken SHT45 wiring was accepted")


def mutations(module, config: str, readback: dict) -> int:
    """Test exact GPIO, I2C address, polling and physical absence guards."""
    cases = (
        ("  sda: GPIO8", "  sda: GPIO7"),
        ("  scl: GPIO9", "  scl: GPIO10"),
        ("  frequency: 400kHz", "  frequency: 100kHz"),
        ("    id: environment_sht4x\n    i2c_id: bus_a",
         "    id: environment_sht4x\n    i2c_id: bus_b"),
        ("    address: 0x44", "    address: 0x45"),
        ("    update_interval: 30s", "    update_interval: 60s"),
        ("    humidity:", "    humidity_missing:"),
    )
    count = 0
    for before, after in cases:
        assert before in config
        fake = config.replace(before, after, 1)
        count += reject(lambda: module.check_configuration(fake))
    fake_readback = deepcopy(readback)
    fake_readback["values"]["SHT4x Status"] = "DETECTED"
    count += reject(lambda: module.check_readback(fake_readback))
    false_approval = deepcopy(readback)
    false_approval["qualified"] = True
    count += reject(lambda: module.check_readback(false_approval))
    return count


def main() -> None:
    """Check the saved physical preflight, plus negative software fixtures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    verified = module.collect()
    written = json.loads(REPORT.read_text())
    assert verified["status"] == written["status"]
    assert verified["files_sha256"] == written["files_sha256"]
    assert verified["release_go"] is False
    source = module.PROFILE.read_text()
    readback = json.loads(module.DEVICE.read_text())
    rejected = mutations(module, source, readback)
    assert rejected == 9
    logger.info("R43315_SHT45_PREFLIGHT_NATIVE=PASS "
                "pins=GPIO8/GPIO9 address=0x44 mutations={} "
                "physical_sensor=NOT_DETECTED ota=0", rejected)


if __name__ == "__main__":
    main()
