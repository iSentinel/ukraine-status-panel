#!/usr/bin/env python3
"""Offline negative tests for the EM50 direct-vs-panel parity gate."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


SOURCE = Path(__file__).with_name("shelly-em50-live-parity.py")


def load():
    """Load the acceptance implementation without invoking its network CLI."""
    spec = spec_from_file_location("shelly_em50_parity", SOURCE)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_snapshot():
    """Use synthetic qualifying read-only Native API data."""
    return {
        "qualified": True, "reason": "VALID_LIVE_SAMPLE",
        "header_live_sample": True, "custom_actions_called": False,
        "mains_channel_index": 0, "mains_voltage": 213.0,
        "expected_header_text": "213V",
        "values": {"Shelly Host": "192.0.2.178",
                   "Shelly Endpoint": "192.0.2.178:80",
                   "Shelly Status": "CONNECTED",
                   "Shelly HTTP Status": "200",
                   "Shelly CH0 Voltage": 213.0},
    }


def must_fail(action):
    """Check that unsafe or stale evidence is rejected."""
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Invalid evidence was accepted")


def main():
    """Exercise panel, direct-RPC and mismatch gates with no HTTP."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    mod = load()
    data = fake_snapshot()
    assert mod.validate_panel(data, 100, 110, "192.0.2.178", 30) == 213
    assert mod.validate_direct({"id": 0, "voltage": 212.8}, 0) == 212.8
    assert mod.compare_voltages(213, 212.8, 5) < 0.21
    must_fail(lambda: mod.validate_panel(
        data, 100, 200, "192.0.2.178", 30))
    must_fail(lambda: mod.validate_direct({"id": 1, "voltage": 220}, 0))
    must_fail(lambda: mod.compare_voltages(213, 200, 5))
    must_fail(lambda: mod.compare_voltages(float("nan"), 213, 5))
    data["expected_header_text"] = "999V"
    must_fail(lambda: mod.validate_panel(
        data, 100, 110, "192.0.2.178", 30))
    data["expected_header_text"] = "213V"
    data["values"]["Shelly CH0 Voltage"] = 999
    must_fail(lambda: mod.validate_panel(
        data, 100, 110, "192.0.2.178", 30))
    data["values"]["Shelly CH0 Voltage"] = 213
    data["qualified"] = False
    must_fail(lambda: mod.validate_panel(
        data, 100, 110, "192.0.2.178", 30))
    logger.info("SHELLY_EM50_PARITY_NATIVE=PASS cases=10 offline")


if __name__ == "__main__":
    main()
