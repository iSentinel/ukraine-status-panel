#!/usr/bin/env python3
"""Read real .469 heap and uptime metrics without invoking device actions."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time

import aioesphomeapi
from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from history_native_api_common import build_client

NAMES = ("Uptime", "Free Heap", "Free PSRAM", "Internal Heap Free",
         "Internal Heap Largest Block", "Internal DMA Largest Block",
         "RGB Late Frame Confirmations", "RGB Hard Restart Attempts")
REQUIRED = NAMES[:6]


def arguments():
    """Bound one passive Native API session."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=int, default=45)
    args = parser.parse_args()
    if not 30 <= args.duration <= 120:
        parser.error("duration must be 30..120 seconds")
    if args.output.exists():
        parser.error("output must not exist")
    return args


def receive(mapping, values, updated, ready):
    """Retain finite sensor values and last event times."""
    def update(event):
        name = mapping.get(getattr(event, "key", None))
        value = getattr(event, "state", None)
        if name and type(value) in (float, int) and math.isfinite(value):
            values[name] = float(value)
            updated[name] = time.monotonic()
            if all(key in values for key in REQUIRED):
                ready.set()
    return update


async def sample(client, args, values, updated, stream):
    """Record sampled values with freshness, not instantaneous heap claims."""
    start = time.monotonic()
    rows = []
    while True:
        now = time.monotonic()
        if not client.is_connected or any(now - updated[k] > 40 for k in REQUIRED):
            raise RuntimeError("Disconnected or stale required state")
        if any(values[k] < 0 for k in REQUIRED):
            raise RuntimeError("Negative physical metric")
        if rows and values["Uptime"] < rows[-1]["values"]["Uptime"]:
            raise RuntimeError("Uptime decreased")
        row = {"kind": "sample", "timestamp": datetime.now(timezone.utc).isoformat(),
               "values": dict(values), "age_s": {k: round(now-v, 2) for k,v in updated.items()}}
        stream.write(json.dumps(row, allow_nan=False)+"\n")
        stream.flush()
        rows.append(row)
        remaining = args.duration - (now-start)
        if remaining <= 0:
            return rows
        await asyncio.sleep(min(5, remaining))


async def observe(args):
    """Require exact identity and discover only numeric read-only sensors."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        info = await client.device_info()
        if info.name != "ukraine-status-panel" or info.project_version != "0.115.469-dev":
            raise RuntimeError("Wrong device identity")
        entities, _ = await client.list_entities_services()
        mapping = {e.key: e.name for e in entities
                   if isinstance(e, aioesphomeapi.SensorInfo) and e.name in NAMES}
        if not all(k in mapping.values() for k in REQUIRED):
            raise RuntimeError("Missing required diagnostic sensor")
        values, updated, ready = {}, {}, asyncio.Event()
        client.subscribe_states(receive(mapping, values, updated, ready))
        await asyncio.wait_for(ready.wait(), timeout=35)
        with args.output.open("x") as stream:
            rows = await sample(client,args,values,updated,stream)
            report = {"kind": "summary", "status": "PASS", "version": info.project_version,
                      "samples": len(rows), "duration_s": args.duration,
                      "range": {k: {"min": min(r["values"][k] for r in rows if k in r["values"]),
                                    "max": max(r["values"][k] for r in rows if k in r["values"])}
                                for k in NAMES if any(k in r["values"] for r in rows)},
                      "read_only": True, "services_invoked": 0,
                      "physical_acceptance": False}
            stream.write(json.dumps(report, allow_nan=False)+"\n")
        logger.info("MEMORY_OBSERVATION=PASS samples={}", len(rows))
        print(json.dumps(report))
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(observe(arguments()))
