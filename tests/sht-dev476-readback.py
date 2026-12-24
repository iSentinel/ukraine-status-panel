#!/usr/bin/env python3
"""Strict read-only SHT4x snapshot for the pinned .476 preview."""

import argparse
import asyncio
from hashlib import sha256
import importlib
import json
import math
import os
from pathlib import Path
import time

import aioesphomeapi as api
from loguru import logger

dev = importlib.import_module("lcd-rgb-dev476-readonly-capture")
STATUS = "SHT4x Status"
TEMP = "Environment Temperature"
HUM = "Environment Humidity"
EXPECTED = {STATUS: api.TextSensorInfo, TEMP: api.SensorInfo,
            HUM: api.SensorInfo}


def discover(entities, services):
    """Reuse exact service-schema guard; require three unique typed sensors."""
    dev.discover(entities, services)
    found = {}
    for entity in entities:
        name = entity.name
        if name not in EXPECTED:
            continue
        if name in found or not isinstance(entity, EXPECTED[name]):
            raise RuntimeError("Duplicate or wrong SHT entity type")
        found[name] = (entity.key, entity.device_id)
    if set(found) != set(EXPECTED) or len(set(found.values())) != 3:
        raise RuntimeError("Missing or aliased SHT entity")
    return {key: name for name, key in found.items()}


def valid(name, event):
    """Reject wrong message types, missing states and impossible values."""
    if getattr(event, "missing_state", True) is not False:
        return False
    if name == STATUS:
        return (isinstance(event, api.TextSensorState)
                and event.state in {"CONNECTED", "STARTING", "NOT DETECTED"})
    if not isinstance(event, api.SensorState):
        return False
    value = event.state
    return (type(value) in (int, float) and math.isfinite(value)
            and (-40 <= value <= 125 if name == TEMP else 0 <= value <= 100))


def snapshot(values, updates, now):
    """Report observed state only, not calibration or module identification."""
    fresh = {k: v for k, v in values.items()
             if 0 <= now - updates[k] <= 40}
    status = fresh.get(STATUS)
    if status == "NOT DETECTED":
        outcome = "NOT_DETECTED"
    elif status == "CONNECTED" and TEMP in fresh and HUM in fresh:
        outcome = "CONNECTED_VALID_REPORTED_VALUES"
    else:
        outcome = "INCOMPLETE_OR_STALE"
    return {"status": outcome, "values": fresh,
            "ages_s": {k: round(now - updates[k], 3) for k in fresh},
            "sensor_model_verified": False, "calibration_verified": False,
            "hardware_qualified": False, "services_invoked": 0,
            "read_only": True, "release_go": False}


async def collect(args):
    """Subscribe for a bounded window; never write to the panel or I2C bus."""
    client = dev.base.build_client(args.config, args.address)
    try:
        await client.connect(login=True)
        info = await client.device_info()
        if (info.name != "ukraine-status-panel"
                or info.project_version != dev.VERSION
                or not info.compilation_time):
            raise RuntimeError("Unexpected device identity")
        entities, services = await client.list_entities_services()
        names = discover(entities, services)
        values, updates = {}, {}

        def on_state(event):
            name = names.get((event.key, event.device_id))
            if name is None:
                return
            if valid(name, event):
                values[name], updates[name] = event.state, time.monotonic()
            else:
                values.pop(name, None)
                updates.pop(name, None)

        client.subscribe_states(on_state)
        await asyncio.sleep(args.duration)
        if not client.is_connected:
            raise RuntimeError("SHT connection lost")
        result = snapshot(values, updates, time.monotonic())
        result.update(version=info.project_version, build=info.compilation_time)
        return result
    finally:
        await client.disconnect()


def main():
    """Pin the profile and write one exclusive private evidence file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=int, default=40)
    args = parser.parse_args()
    if not 35 <= args.duration <= 60:
        parser.error("Duration must be 35..60 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("New output path required")
    if sha256(args.config.read_bytes()).hexdigest() != dev.CONFIG_SHA256:
        parser.error("Exact frozen .476 config required")
    result = asyncio.run(collect(args))
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")
    logger.info("SHT_DEV476_READBACK={} hardware_qualified=False",
                result["status"])
    return 0 if result["status"] != "INCOMPLETE_OR_STALE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
