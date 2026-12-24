#!/usr/bin/env python3
"""Observe .471 heap, DMA, stack and page state with per-sensor receipt ages."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import runpy
import time

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(ROOT / "scripts/panel-471-heap-readonly.py"))
NAMES = BASE["NAMES"] + (
    "Free Heap", "LCD Logical Page Index", "Panel Loop Stack Headroom",
    "Wi-Fi RSSI",
)


def snapshot(values, updates, now):
    """Preserve independent publication ages; never invent atomic readings."""
    if set(values) != set(NAMES) or set(updates) != set(NAMES):
        raise ValueError("Incomplete sensor observation")
    ages = {name: now - updates[name] for name in NAMES}
    if any(not math.isfinite(age) or not 0 <= age <= 40
           for age in ages.values()):
        raise ValueError("Missing or stale sensor")
    if any(type(v) not in (int, float) or not math.isfinite(v)
           for v in values.values()):
        raise ValueError("Non-finite sensor")
    return {"kind": "sample",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "monotonic_s": now, "values": dict(values), "age_s": ages}


async def sample(args, client, stream, values, updated):
    """Bound one subscription and maintain monotonic uptime."""
    start = time.monotonic()
    previous = None
    count = 0
    while True:
        now = time.monotonic()
        if not client.is_connected:
            raise RuntimeError("Native API disconnected")
        row = snapshot(values, updated, now)
        uptime = row["values"]["Uptime"]
        if previous is not None and uptime < previous:
            raise RuntimeError("Device uptime decreased")
        previous = uptime
        stream.write(json.dumps(row, allow_nan=False) + "\n")
        stream.flush()
        count += 1
        remaining = args.duration - (time.monotonic() - start)
        if remaining <= 0:
            return count
        await asyncio.sleep(min(args.interval, remaining))


def main():
    """Reuse guarded identity, encrypted connection and exclusive output."""
    args = BASE["arguments"]()
    # Replace only the local observer's sensor list and sampling callback.
    # The original script and firmware are not changed.
    observe = BASE["observe"]
    observe.__globals__["NAMES"] = NAMES
    observe.__globals__["samples"] = sample
    asyncio.run(observe(args))
    logger.info("CORRELATED471_COMPLETE services=0")


if __name__ == "__main__":
    main()
