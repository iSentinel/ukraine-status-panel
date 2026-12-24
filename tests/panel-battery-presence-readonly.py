#!/usr/bin/env python3
"""Read battery installation switch and ADC on ESP32 without device actions."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from loguru import logger

from history_native_api_common import build_client, verify_device


ROOT = Path(__file__).resolve().parents[1]
NAMES = {"Battery Installed", "Panel Battery Voltage"}


def arguments():
    """Require a selected panel and a new local report path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--expected-version", default="0.115.415-dev")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new inside an existing directory")
    return args


def summarize(states):
    """Never infer physical battery presence from ADC voltage alone."""
    installed = states.get("Battery Installed")
    if type(installed) is not bool:
        installed = None
    raw = states.get("Panel Battery Voltage")
    voltage = float(raw) if type(raw) in (float, int) else None
    if voltage is not None and not math.isfinite(voltage):
        voltage = None
    return {
        "battery_installed_setting": installed,
        "adc_voltage": voltage,
        "voltage_confirms_physical_battery": False,
        "needs_physical_confirmation": True,
    }


async def capture(args):
    """Subscribe to two non-secret entities without invoking services."""
    config = ROOT / "firmware/ukraine-status-panel.yaml"
    client = build_client(config, args.address)
    values = {}
    ready = asyncio.Event()
    await client.connect(login=True)
    try:
        await verify_device(
            client, config, expected_project_version=args.expected_version)
        entities, services = await client.list_entities_services()
        keys = {e.key: e.name for e in entities if e.name in NAMES}
        if set(keys.values()) != NAMES:
            raise ValueError("Battery installed switch or ADC entity missing")

        def on_state(value):
            """Only remember two explicitly allowlisted read-only values."""
            name = keys.get(getattr(value, "key", None))
            if name:
                values[name] = getattr(value, "state", None)
            if NAMES.issubset(values):
                ready.set()

        client.subscribe_states(on_state)
        await asyncio.wait_for(ready.wait(), timeout=20)
        info = await client.device_info()
        result = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "version": info.project_version,
            "native_api_services_seen": len(services),
            "native_api_actions_called": 0,
            **summarize(values),
        }
        return result
    finally:
        await client.disconnect()


def main():
    """Persist one read-only snapshot without overwriting evidence."""
    args = arguments()
    result = asyncio.run(capture(args))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    logger.info(
        "PANEL_BATTERY_READONLY=PASS setting={} adc={} physical_confirmed=False",
        result["battery_installed_setting"], result["adc_voltage"])


if __name__ == "__main__":
    main()
