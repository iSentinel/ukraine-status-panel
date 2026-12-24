#!/usr/bin/env python3
"""Collect bounded, read-only QR423 RGB health without invoking API actions."""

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


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "RGB Late Frame Confirmations",
    "RGB Hard Restart Attempts",
    "LCD Logical Page Index",
    "Uptime",
)
OPTIONAL = ("Free Heap", "Free PSRAM", "Wi-Fi RSSI")
NAMES = REQUIRED + OPTIONAL


def arguments():
    """Parse the exact device, configuration and bounded capture window."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--expected", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument("--max-age", type=int, default=45)
    args = parser.parse_args()
    if not 20 <= args.duration <= 120 or not 5 <= args.interval <= 20:
        parser.error("duration 20..120, interval 5..20 required")
    if not 20 <= args.max_age <= 90:
        parser.error("max-age 20..90 required")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must be new, in an existing directory")
    if not args.config.is_file():
        parser.error("existing Noise API config required")
    return args


def discover(entities):
    """Accept only unambiguous named numeric sensors from this panel."""
    names = {}
    for entity in entities:
        name = str(getattr(entity, "name", ""))
        if name not in NAMES:
            continue
        if (name in names or
                not isinstance(entity, aioesphomeapi.SensorInfo)):
            raise ValueError("Duplicate or nonnumeric required sensor")
        names[name] = entity.key
    if not set(REQUIRED).issubset(names):
        raise ValueError("Missing required RGB or uptime sensors")
    if len(set(names.values())) != len(names):
        raise ValueError("Aliased sensor key")
    return {key: name for name, key in names.items()}


def good_number(name, value):
    """Reject invalid values and impossible counter/page values."""
    if type(value) not in (float, int) or not math.isfinite(value):
        return None
    number = float(value)
    if name in REQUIRED[:3]:
        cap = 127 if name == "LCD Logical Page Index" else 4294967295
        if number < 0 or number > cap or int(number) != number:
            return None
    if name == "Uptime" and number < 0:
        return None
    return number


def receive(mapping, values, updated, ready):
    """Cache only approved numeric sensor readings, never action results."""
    def on_state(message):
        name = mapping.get(getattr(message, "key", None))
        if name is None:
            return
        number = good_number(name, getattr(message, "state", None))
        if number is None:
            return
        values[name] = number
        updated[name] = time.monotonic()
        if set(REQUIRED).issubset(values):
            ready.set()
    return on_state


def write_line(stream, record):
    """Append an independently readable bounded telemetry JSON line."""
    stream.write(json.dumps(record, allow_nan=False) + "\n")
    stream.flush()


def sample(client, values, updated, max_age):
    """Reject lost connections or stale RGB/uptime data."""
    if not client.is_connected:
        raise RuntimeError("Native API disconnected")
    age = {name: round(time.monotonic() - tick, 2)
           for name, tick in updated.items()}
    if any(name not in age or age[name] > max_age for name in REQUIRED):
        raise RuntimeError("Required RGB sensor stale")
    return {"kind": "sample",
            "utc": datetime.now(timezone.utc).isoformat(),
            "values": dict(values), "age_seconds": age}


async def capture(args, client, stream, values, updated):
    """Capture one bounded interval without any device-side commands."""
    began = time.monotonic()
    count = 0
    while True:
        write_line(stream, sample(client, values, updated, args.max_age))
        count += 1
        remaining = args.duration - (time.monotonic() - began)
        if remaining <= 0:
            break
        await asyncio.sleep(min(args.interval, remaining))
    write_line(stream, {"kind": "summary", "samples": count,
                        "status": "PASS_TELEMETRY_NOT_OPTICAL",
                        "api_service_calls": 0})
    os.fsync(stream.fileno())
    return count


async def run(args):
    """Connect, verify identity, ignore services and subscribe to sensors."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        info = await client.device_info()
        if (info.name != "ukraine-status-panel" or
                info.project_version != args.expected):
            raise RuntimeError("Unexpected physical firmware identity")
        entities, services = await client.list_entities_services()
        mapping = discover(entities)
        values, updated, ready = {}, {}, asyncio.Event()
        client.subscribe_states(receive(mapping, values, updated, ready))
        await asyncio.wait_for(ready.wait(), timeout=30)
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            write_line(stream, {"kind": "meta", "firmware": args.expected,
                               "service_definitions_ignored": len(services),
                               "services_invoked": 0, "read_only": True})
            count = await capture(args, client, stream, values, updated)
            logger.info("QR423_READONLY_RGB=PASS samples={} services_called=0",
                        count)
    finally:
        await client.disconnect()


def main():
    """Provide one safe read-only Native API capture."""
    asyncio.run(run(arguments()))


if __name__ == "__main__":
    main()
