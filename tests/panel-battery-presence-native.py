#!/usr/bin/env python3
"""Verify battery presence never follows an untrusted ADC reading."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load_probe():
    """Import the exact read-only live probe without contacting a device."""
    path = ROOT / "tests/panel-battery-presence-readonly.py"
    spec = spec_from_file_location("usp_battery_readonly", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cases(probe):
    """Reject ambiguous presence and nonfinite ADC values."""
    base = {"Battery Installed": False, "Panel Battery Voltage": 4.40}
    disabled = probe.summarize(base)
    assert disabled["battery_installed_setting"] is False
    assert disabled["adc_voltage"] == 4.4
    assert disabled["voltage_confirms_physical_battery"] is False
    assert probe.summarize(dict(base, **{"Battery Installed": True}))[
        "battery_installed_setting"] is True
    assert probe.summarize(dict(base, **{"Battery Installed": "ON"}))[
        "battery_installed_setting"] is None
    assert probe.summarize({"Panel Battery Voltage": 4.2})[
        "battery_installed_setting"] is None
    assert probe.summarize(dict(base, **{
        "Panel Battery Voltage": float("nan")}))["adc_voltage"] is None
    assert probe.summarize(dict(base, **{
        "Panel Battery Voltage": float("inf")}))["adc_voltage"] is None
    assert all(not probe.summarize(dict(base, **{
        "Panel Battery Voltage": voltage}))[
        "voltage_confirms_physical_battery"] for voltage in
        (4.0, 4.2, 4.4, 4.65))
    return 7


def main():
    """Test interpretation, not a real battery or installed switch."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info(
        "PANEL_BATTERY_PRESENCE_NATIVE=PASS cases={} device_writes=0",
        cases(load_probe()))


if __name__ == "__main__":
    main()
