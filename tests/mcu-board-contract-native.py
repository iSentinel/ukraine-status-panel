#!/usr/bin/env python3
"""Prove the 7B board guard detects common incompatible board changes."""

import argparse
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(ROOT / "scripts/mcu-board-contract.py"))
CONFIG = ROOT / "firmware/ukraine-status-panel-ai-quota-rv10-preview-0.115.468-dev.yaml"


def require(ok: bool, label: str) -> None:
    """Keep test predicates active in optimized Python."""
    if not ok:
        raise AssertionError(label)


def mutations(data: dict) -> list:
    """Generate independently modified copies of the actual board configuration."""
    display = API["select"](data, "display", "panel")
    touch = API["select"](data, "touchscreen", "panel_touch")
    hub = API["select"](data, "waveshare_io_ch32v003", "wave_hub")
    sensor = API["select"](data, "sensor", "environment_sht4x")
    bus = API["select"](data, "i2c", "bus_a")
    return [
        (display["dimensions"], "width", "800", "dimensions"),
        (display["data_pins"]["red"], 0, "GPIO35", "data_pins"),
        (display["data_pins"]["green"], 1, "GPIO37", "data_pins"),
        (display, "pclk_frequency", "30MHz", "pclk_frequency"),
        (display, "pclk_inverted", "false", "pclk_inverted"),
        (display["reset_pin"], "number", "1", "reset_pin"),
        (data["psram"], "mode", "quad", "psram"),
        (data["psram"], "speed", "40MHz", "psram"),
        (data["esp32"], "flash_size", "8MB", "flash"),
        (bus, "sda", "GPIO13", "bus"),
        (hub, "address", "0x25", "hub"),
        (touch, "interrupt_pin", "GPIO7", "touch"),
        (touch["reset_pin"], "number", "3", "touch"),
        (sensor, "address", "0x70", "sensor"),
        (API["select"](data, "output", "buzzer_pwm"), "pin", "GPIO36", "buzzer"),
        (API["select"](data, "switch", "usb_can_select")["pin"],
         "number", "2", "gates"),
    ]


def test_changes(data: dict) -> int:
    """Apply and undo each mutation; reject replacement of the helper as well."""
    count = 0
    for container, key, value, expected in mutations(data):
        original = container[key]
        try:
            container[key] = value
            require(expected in API["check"](data), expected)
            count += 1
        finally:
            container[key] = original
    altered = deepcopy(data)
    altered["ch422g"] = altered.pop("waveshare_io_ch32v003")
    try:
        API["check"](altered)
    except KeyError:
        count += 1
    else:
        raise AssertionError("helper substitution accepted")
    require(API["check"](data) == [], "reference board")
    return count


def invalid_inputs(data: dict) -> int:
    """Reject ambiguous YAML and malformed components on local fixtures."""
    with TemporaryDirectory(prefix="usp-eng03-board-input-") as folder:
        path = Path(folder) / "test.yaml"
        for raw in ("esp32: {}\\nesp32: {}",
                    "esp32:\\n  flash_size: 8MB\\n  flash_size: 16MB",
                    "display: [not a mapping]", "- invalid root"):
            path.write_text(raw.replace("\\n", "\n"))
            try:
                loaded = API["load"](path)
                if "display" in loaded:
                    API["select"](loaded, "display", "panel")
            except ValueError:
                continue
            raise AssertionError("Malformed configuration accepted")
        path.write_text("secret: !secret opaque_name\n")
        require(API["load"](path) == {"secret": "opaque_name"},
                "secret tags remain unresolved")
    broken = deepcopy(data)
    broken["display"] = ["not a mapping"]
    try:
        API["check"](broken)
    except ValueError:
        return 6
    raise AssertionError("Malformed display accepted")


def main() -> None:
    """Test source configuration only; no hardware calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = API["load"](CONFIG)
    require(API["check"](data) == [], "reference board")
    count = test_changes(data) + invalid_inputs(data)
    logger.info("MCU_BOARD_NATIVE=PASS negative={} network=0", count)


if __name__ == "__main__":
    main()
