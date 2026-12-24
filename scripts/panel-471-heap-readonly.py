#!/usr/bin/env python3
"""Sample internal heap fragmentation on .471 without issuing API actions."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time

import aioesphomeapi
from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from history_native_api_common import build_client  # noqa: E402

NAMES = ("Internal Heap Free", "Internal Heap Largest Block",
         "Internal DMA Largest Block", "Free PSRAM", "Uptime",
         "RGB Late Frame Confirmations", "RGB Hard Restart Attempts")
CONFIG = ROOT / "firmware/ukraine-status-panel-ai-hidden-preview-0.115.471-dev.yaml"


def arguments(argv=None):
    """Require the exact board, version and a safe finite observation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--duration", type=int, default=45)
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args(argv)
    if args.address != "192.0.2.209" or args.expected_version != "0.115.471-dev":
        parser.error("Unexpected address or firmware version")
    if args.config.resolve() != CONFIG.resolve():
        parser.error("Exact .471 config required")
    if not 30 <= args.duration <= 90 or args.interval != 5:
        parser.error("Require 30..90s and 5s interval")
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        parser.error("Require a new output in an existing directory")
    return args


def callback(mapping, values, observed, ready):
    """Keep only exact finite sensors, with last-update clock."""
    def update(event):
        name = mapping.get(getattr(event, "key", None))
        if name is None:
            return
        value = getattr(event, "state", None)
        if type(value) not in (int, float) or not math.isfinite(value):
            return
        values[name] = float(value)
        observed[name] = time.monotonic()
        if len(values) == len(NAMES):
            ready.set()
    return update


async def samples(args, client, stream, values, updated):
    """Capture bounded snapshots; reject lost identity, freshness and resets."""
    started = time.monotonic()
    prior_uptime = None
    count = 0
    while True:
        now = time.monotonic()
        if not client.is_connected or any(
                name not in updated or now - updated[name] > 45 for name in NAMES):
            raise RuntimeError("Disconnected or stale heap sensor")
        uptime = values["Uptime"]
        if prior_uptime is not None and uptime < prior_uptime:
            raise RuntimeError("Panel uptime decreased")
        prior_uptime = uptime
        record = {"kind": "sample", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                  "values": dict(values), "services_invoked": 0}
        stream.write(json.dumps(record, allow_nan=False) + "\n")
        stream.flush()
        count += 1
        remaining = args.duration - (time.monotonic() - started)
        if remaining <= 0:
            break
        await asyncio.sleep(min(args.interval, remaining))
    return count


async def observe(args):
    """Use encrypted Native API read-only subscription for all metrics."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        info = await client.device_info()
        assert info.name == "ukraine-status-panel"
        assert info.project_version == args.expected_version
        entities, _ = await client.list_entities_services()
        mapping = {sensor.key: sensor.name for sensor in entities
                   if isinstance(sensor, aioesphomeapi.SensorInfo)
                   and sensor.name in NAMES}
        if set(mapping.values()) != set(NAMES):
            raise RuntimeError("Required fragmentation sensors missing")
        values, updated, ready = {}, {}, asyncio.Event()
        client.subscribe_states(callback(mapping, values, updated, ready))
        await asyncio.wait_for(ready.wait(), timeout=25)
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps({"kind": "meta", "version": info.project_version,
                                     "services_invoked": 0}) + "\n")
            count = await samples(args, client, stream, values, updated)
            stream.write(json.dumps({"kind": "summary", "samples": count,
                                     "status": "READONLY_NOT_OPTICAL"}) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        await client.disconnect()
    logger.info("HEAP471_READONLY=PASS samples={} services=0", count)


def main():
    """Perform one read-only run, or show --help."""
    asyncio.run(observe(arguments()))


if __name__ == "__main__":
    main()
