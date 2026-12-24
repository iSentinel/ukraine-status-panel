#!/usr/bin/env python3
"""Check SHT45 wiring in installed .441 source against saved device readback."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ("firmware/ukraine-status-panel-silhouettes-"
                  "production-0.115.441-dev.yaml")
DEVICE = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                 "20261119/physical-sht-final441-readonly.json")
SOURCE = ROOT / "components/usp_optional_sht4x/sensor.py"
REPROBE = ROOT / "components/usp_optional_sht4x/reprobe_policy.h"


def require(test: bool, message: str) -> None:
    """Reject changed hardware wiring contracts without guessing."""
    if not test:
        raise ValueError(message)


def check_configuration(text: str) -> None:
    """Validate exact shared I2C GPIO and SHT45 address in installed YAML."""
    bus = "\ni2c:\n"
    require(text.count(bus) == 1, "I2C bus definition missing or ambiguous")
    lines = text.split(bus, 1)[1].split("\n\n", 1)[0]
    expected = ("  id: bus_a", "  sda: GPIO8", "  scl: GPIO9",
                "  frequency: 400kHz", "  scan: true")
    for marker in expected:
        require(marker in lines.splitlines(), f"Invalid I2C bus: {marker}")
    anchor = "  - platform: usp_optional_sht4x\n"
    require(text.count(anchor) == 1, "Missing or duplicate SHT4x sensor")
    body = text.split(anchor, 1)[1].split("\n  - platform:", 1)[0]
    for marker in ("    id: environment_sht4x",
                   "    i2c_id: bus_a", "    address: 0x44",
                   "    update_interval: 30s", "    temperature:",
                   "    humidity:"):
        require(marker in body.splitlines(), f"SHT45 mapping drift: {marker}")


def check_driver_and_wiring(schema: str, retry: str, notes: str) -> None:
    """Pin quiet retry intervals and no-solder assembly recommendations."""
    require("i2c.i2c_device_schema(0x44)" in schema,
            "Component no longer defaults to SHT45 address 0x44")
    require('cv.polling_component_schema("30s")' in schema,
            "SHT45 polling unexpectedly changed")
    require("NEVER_SEEN_INTERVAL_MS = 300000U" in retry,
            "First-absence scan interval changed")
    require("RECONNECT_INTERVAL_MS = 60000U" in retry,
            "Reconnect interval changed")
    for name in ("HY2.0-4P", "GPIO8 / SDA", "GPIO9 / SCL", "3V3"):
        require(name in notes, f"Missing solderless wiring guidance: {name}")


def check_readback(data: dict) -> None:
    """Never infer a successful SHT45 reading from an absent sensor."""
    require(data["version"] == "0.115.441-dev",
            "Saved readback was obtained from another firmware")
    require(data["values"]["SHT4x Status"] == "NOT DETECTED",
            "Sensor absence evidence is no longer current")
    require(data["qualified"] is False,
            "Physical accuracy or presence was falsely approved")
    require(data["custom_actions_called"] == 0,
            "Device readback was not strictly read-only")


def collect() -> dict:
    """Create a source-only wiring preflight without probing the panel."""
    config = PROFILE.read_text()
    schema, retry = SOURCE.read_text(), REPROBE.read_text()
    notes = (ROOT / "docs/HARDWARE_ASSEMBLY.md").read_text()
    readback = json.loads(DEVICE.read_text())
    check_configuration(config)
    check_driver_and_wiring(schema, retry, notes)
    check_readback(readback)
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "SOURCE_WIRING_PASS_SHT45_PHYSICAL_NOT_DETECTED",
        "firmware": "0.115.441-dev", "i2c": "bus_a",
        "sda_gpio": 8, "scl_gpio": 9, "frequency_hz": 400000,
        "sensor_address": "0x44", "poll_s": 30,
        "never_seen_reprobe_s": 300, "reconnect_reprobe_s": 60,
        "readback": "NOT DETECTED",
        "files_sha256": {
            str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
            for path in (PROFILE, SOURCE, REPROBE, DEVICE)
        },
        "module_physical_presence_confirmed": False,
        "connector_pinout_measured": False,
        "device_contacts": 0, "ota_attempts": 0, "release_go": False,
    }


def main() -> None:
    """Write a new evidence receipt, never change the physical panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = collect()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and parent must exist")
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
    with os.fdopen(descriptor, "w") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
        file.write("\n")
    logger.info("SHT45_PREFLIGHT={} i2c=0x44 pins=GPIO8/9 release=NO_GO",
                report["status"])


if __name__ == "__main__":
    main()
