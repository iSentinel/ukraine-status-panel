#!/usr/bin/env python3
"""Capture future RGB diagnostics via encrypted read-only Native API."""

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


NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def get_args():
    """Require exact future version and explicit permission to subscribe."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--max-age", type=int, default=30)
    parser.add_argument("--enable-future-capture", action="store_true")
    args = parser.parse_args()
    if not args.enable_future_capture:
        parser.error("Future capture disabled unless explicitly enabled")
    if args.expected_version == "0.115.421-dev":
        parser.error("Installed .421 lacks the RGB diagnostics")
    if not 20 <= args.duration <= 900 or not 5 <= args.interval <= 60:
        parser.error("Duration 20..900s and interval 5..60s required")
    if not 15 <= args.max_age <= 120:
        parser.error("Freshness limit must be 15..120s")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new in an existing directory")
    if not args.config.is_file():
        parser.error("Existing local config with Noise key required")
    return args


def discover(entities, services):
    """Require three exact unique numeric sensors, and zero API actions."""
    if services:
        raise RuntimeError("Unexpected custom services on production API")
    found = {}
    for entity in entities:
        name = str(getattr(entity, "name", ""))
        if name in NAMES:
            if name in found or not isinstance(entity, aioesphomeapi.SensorInfo):
                raise RuntimeError("Duplicate or non-sensor RGB metric")
            found[name] = entity.key
    if set(found) != set(NAMES) or len(set(found.values())) != len(NAMES):
        raise RuntimeError("Missing or aliased future RGB diagnostic sensor")
    return {key: name for name, key in found.items()}


def callback(keys, values, updates, ready):
    """Cache only finite numeric readings from the exact known sensor keys."""
    def on_state(message):
        name = keys.get(getattr(message, "key", None))
        if name is None:
            return
        raw = getattr(message, "state", None)
        if type(raw) not in (float, int):
            return  # Never coerce bool or numeric-looking strings.
        value = float(raw)
        maximum = 127 if name == NAMES[2] else 4294967295
        if (not math.isfinite(value) or value < 0
                or value > maximum or value != int(value)):
            return
        values[name] = value
        updates[name] = time.monotonic()
        if len(values) == len(NAMES):
            ready.set()
    return on_state


def record(stream, row):
    """Append one JSON record, without nonstandard numeric constants."""
    stream.write(json.dumps(row, allow_nan=False, ensure_ascii=False) + "\n")
    stream.flush()


def sample_row(client, values, updates, maximum_age):
    """Reject disconnections and stale observations instead of using zero."""
    if not client.is_connected:
        raise RuntimeError("Native API disconnected during RGB capture")
    now = time.monotonic()
    if any(name not in updates or now - updates[name] > maximum_age
           for name in NAMES):
        raise RuntimeError("Future RGB metric missing or stale")
    return {
        "kind": "sample",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "values": {name: values[name] for name in NAMES},
        "age_s": {name: round(now - updates[name], 3) for name in NAMES},
    }


async def sample_loop(args, client, stream, values, updates):
    """Sample cached live states at fixed cadence and close with a footer."""
    started = time.monotonic()
    count = 0
    while True:
        record(stream, sample_row(client, values, updates, args.max_age))
        count += 1
        remaining = args.duration - (time.monotonic() - started)
        if remaining <= 0:
            break
        await asyncio.sleep(min(args.interval, remaining))
    record(stream, {"kind": "summary", "samples": count, "read_only": True,
                    "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"})
    os.fsync(stream.fileno())
    return count


async def collect(args):
    """Verify live device identity and produce exclusive private JSONL."""
    client = build_client(args.config, args.address)
    try:
        await client.connect(login=True)
        info = await client.device_info()
        if (info.name != "ukraine-status-panel"
                or info.project_version != args.expected_version
                or not info.compilation_time):
            raise RuntimeError("Unexpected physical panel identity/version")
        entities, services = await client.list_entities_services()
        keys = discover(entities, services)
        values, updates, ready = {}, {}, asyncio.Event()
        client.subscribe_states(callback(keys, values, updates, ready))
        await asyncio.wait_for(ready.wait(), timeout=30)
        descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            record(stream, {"kind": "meta", "schema": 1,
                            "source": "native_api_readonly",
                            "version": info.project_version,
                            "native_identity_checked": True,
                            "read_only": True})
            count = await sample_loop(args, client, stream, values, updates)
            logger.info("RGB_NATIVE_READONLY=PASS samples={} version={}",
                        count, info.project_version)
    finally:
        await client.disconnect()


def main():
    """Run one bounded explicit session; never issue device actions."""
    args = get_args()
    asyncio.run(collect(args))


if __name__ == "__main__":
    main()
