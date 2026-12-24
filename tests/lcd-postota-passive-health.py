#!/usr/bin/env python3
"""Observe post-OTA uptime and RGB counters without invoking API services."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import time

import aioesphomeapi
from loguru import logger

from history_native_api_common import build_client


REQUIRED = ("Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI")
OPTIONAL = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
            "LCD Logical Page Index")
NAMES = REQUIRED + OPTIONAL


def args_parse():
    """Bound a purely passive, single-session Native API observation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--duration", type=int, default=70)
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args()
    if not 20 <= args.duration <= 180:
        parser.error("duration must be 20..180 seconds")
    if not 5 <= args.interval <= 20:
        parser.error("interval must be 5..20 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must be new in an existing directory")
    return args


def callback(keymap, values, updated, ready):
    """Store only exact numeric sensor values and observation timestamps."""
    def on_state(event):
        name = keymap.get(getattr(event, "key", None))
        if name is None:
            return
        value = getattr(event, "state", None)
        if type(value) not in (int, float) or not math.isfinite(value):
            return
        values[name] = float(value)
        updated[name] = time.monotonic()
        if all(item in values for item in REQUIRED):
            ready.set()
    return on_state


def write_line(stream, record):
    """Append one durable JSONL observation without touching the device."""
    stream.write(json.dumps(record, allow_nan=False) + "\n")
    stream.flush()


async def sample(args, client, stream, values, updated):
    """Require live metrics and retain source freshness over time."""
    start = time.monotonic()
    samples = 0
    while True:
        now = time.monotonic()
        if not client.is_connected:
            raise RuntimeError("Native API disconnected during capture")
        if any(name not in updated or now - updated[name] > 40
               for name in REQUIRED):
            raise RuntimeError("Required metric missing or stale")
        write_line(stream, {
            "kind": "sample",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "values": dict(values),
            "age_s": {k: round(now - v, 2) for k, v in updated.items()},
        })
        samples += 1
        remaining = args.duration - (time.monotonic() - start)
        if remaining <= 0:
            break
        await asyncio.sleep(min(args.interval, remaining))
    write_line(stream, {"kind": "summary", "samples": samples,
                        "status": "PASS_NOT_OPTICAL_ACCEPTANCE"})
    os.fsync(stream.fileno())
    return samples


async def observe(args):
    """Subscribe to sensors; discover services but never execute any."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        info = await client.device_info()
        if (info.name != "ukraine-status-panel"
                or info.project_version != args.expected_version):
            raise RuntimeError("Unexpected project identity/version")
        entities, services = await client.list_entities_services()
        keymap = {e.key: e.name for e in entities
                  if isinstance(e, aioesphomeapi.SensorInfo)
                  and e.name in NAMES}
        if not all(name in keymap.values() for name in REQUIRED):
            raise RuntimeError("Required physical diagnostics absent")
        values, updated, ready = {}, {}, asyncio.Event()
        client.subscribe_states(callback(keymap, values, updated, ready))
        await asyncio.wait_for(ready.wait(), timeout=25)
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as stream:
            write_line(stream, {
                "kind": "meta", "version": info.project_version,
                "available_sensors": sorted(keymap.values()),
                "advertised_custom_service_count": len(services),
                "services_invoked": 0, "read_only": True,
            })
            count = await sample(args, client, stream, values, updated)
        logger.info("POSTOTA_PASSIVE=PASS samples={} services_invoked=0",
                    count)
    finally:
        await client.disconnect()


def main():
    """Run one bounded source-only session, with normal --help support."""
    asyncio.run(observe(args_parse()))


if __name__ == "__main__":
    main()
