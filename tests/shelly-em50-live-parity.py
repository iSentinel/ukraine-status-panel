#!/usr/bin/env python3
"""Compare a recent ESP32 Native API Shelly sample with read-only direct RPC."""

import argparse
import json
import math
from pathlib import Path
import time
from urllib.request import urlopen

from loguru import logger


def finite_voltage(value):
    """Reject booleans, missing values and non-finite readings."""
    return type(value) in (int, float) and math.isfinite(value)


def validate_panel(snapshot, modified, now, host, max_age):
    """Require a recent qualified measurement from the expected Shelly."""
    if max_age <= 0 or modified > now + 2 or now - modified > max_age:
        raise ValueError("Panel snapshot too old or timestamp invalid")
    values = snapshot.get("values", {})
    checks = (
        snapshot.get("qualified") is True,
        snapshot.get("reason") == "VALID_LIVE_SAMPLE",
        snapshot.get("header_live_sample") is True,
        snapshot.get("custom_actions_called") is False,
        values.get("Shelly Host") == host,
        values.get("Shelly Endpoint") == f"{host}:80",
        values.get("Shelly Status") == "CONNECTED",
        str(values.get("Shelly HTTP Status")) == "200",
        snapshot.get("mains_channel_index") in (0, 1),
        finite_voltage(snapshot.get("mains_voltage")),
    )
    if not all(checks):
        raise ValueError("Invalid panel Shelly read-only snapshot")
    channel = snapshot["mains_channel_index"]
    volts = float(snapshot["mains_voltage"])
    if snapshot.get("expected_header_text") != f"{volts:.0f}V":
        raise ValueError("Panel header voltage mismatches reading")
    channel_value = values.get(f"Shelly CH{channel} Voltage")
    if not finite_voltage(channel_value) or (
            abs(float(channel_value) - volts) > 0.02):
        raise ValueError("Selected Shelly channel differs from header")
    return volts


def validate_direct(document, channel):
    """Accept only an EM1 status with finite voltage and matching channel."""
    if not isinstance(document, dict) or document.get("id") != channel:
        raise ValueError("Unexpected EM1 response channel")
    voltage = document.get("voltage")
    if not finite_voltage(voltage):
        raise ValueError("Direct EM1 voltage unavailable")
    return float(voltage)


def compare_voltages(panel, direct, tolerance):
    """Compare independent read-only values, allowing sampling delay."""
    if not (finite_voltage(panel) and finite_voltage(direct)):
        raise ValueError("Missing or invalid voltage")
    if not math.isfinite(tolerance) or tolerance < 0 or tolerance > 20:
        raise ValueError("Invalid voltage tolerance")
    delta = round(abs(panel - direct), 3)
    if delta > tolerance:
        raise ValueError(f"Voltage mismatch: {delta:.3f} V")
    return delta


def get_direct(host, channel, timeout):
    """Issue exactly one read-only Shelly EM1.GetStatus call."""
    url = f"http://{host}:80/rpc/EM1.GetStatus?id={channel}"
    with urlopen(url, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError(f"Direct RPC HTTP {response.status}")
        raw = response.read(4097)
    if len(raw) > 4096:
        raise ValueError("Direct RPC response too large")
    return validate_direct(json.loads(raw), channel)


def main():
    """Save one non-overwriting proof without device setting changes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-age-seconds", type=float, default=30)
    parser.add_argument("--tolerance-volts", type=float, default=5)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and parent must exist")
    if args.host != "192.0.2.178":
        parser.error("This acceptance probe is restricted to the known EM50")
    snapshot = json.loads(args.snapshot.read_text())
    panel = validate_panel(snapshot, args.snapshot.stat().st_mtime,
                           time.time(), args.host, args.max_age_seconds)
    direct = get_direct(args.host, snapshot["mains_channel_index"], 4)
    delta = compare_voltages(panel, direct, args.tolerance_volts)
    report = {
        "status": "PASS_EM50_READONLY_VOLTAGE_PARITY",
        "panel_volts": panel, "direct_volts": direct,
        "absolute_delta_volts": delta,
        "max_delta_volts": args.tolerance_volts,
        "sample_time_separation_unmeasured": True,
        "visual_lcd_confirmed": False,
        "device_settings_changed": False,
    }
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("SHELLY_EM50_PARITY=PASS delta_volts={}", delta)


if __name__ == "__main__":
    main()
