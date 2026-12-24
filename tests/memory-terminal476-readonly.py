#!/usr/bin/env python3
"""Read retained .476 memory outcome without invoking device services."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time

import aioesphomeapi
from loguru import logger

from history_native_api_common import build_client

VERSION = "0.115.476-dev"
NAME = "Memory Window Terminal"
END_NAMES = ("RUNNING", "DEADLINE", "COMPLETE", "INVALID_OWNER",
             "INVALID_CLOCK", "INVALID_CONTEXT", "OVER_BUDGET",
             "INVALID_HEAP", "PROTOCOL")
FIELDS = ("end", "polls", "busy", "cooldown", "attempts", "ok", "fail")
REASONS = ("paused", "unsupported", "missing_frame", "incomplete_frame",
           "failed_display", "invalid_owner", "active_render", "submit_failed")
PATTERN = re.compile(
    r"v=4 " + " ".join(fr"{key}=([0-9]{{1,4}})" for key in FIELDS)
    + r" reasons=" + ",".join([r"([0-9]{1,4})"] * len(REASONS))
)


def decode(value):
    """Validate firmware v4 counters, conservation and exclusive reasons."""
    if value in ("PENDING", "OWNER_UNAVAILABLE"):
        return {"status": value}
    if not isinstance(value, str) or len(value) >= 192:
        raise ValueError("Invalid terminal length or type")
    match = PATTERN.fullmatch(value)
    if not match:
        raise ValueError("Malformed terminal report")
    numbers = list(map(int, match.groups()))
    r = dict(zip(FIELDS, numbers[:len(FIELDS)]))
    reasons = dict(zip(REASONS, numbers[len(FIELDS):]))
    end, polls, busy, cool, attempts, ok, fail = r.values()
    if not (1 <= end <= 8 and polls <= 4865 and busy <= 4865
            and cool <= 4865 and attempts <= 8 and ok <= 8 and fail <= 1):
        raise ValueError("Terminal report exceeds contract bounds")
    if polls != busy + cool + attempts or attempts != ok + fail:
        raise ValueError("Terminal report conservation failure")
    if any(n > 4865 for n in reasons.values()) or sum(reasons.values()) != busy:
        raise ValueError("Busy reason conservation failure")
    if end == 2 and (attempts != 8 or ok != 8):
        raise ValueError("Complete requires eight successful attempts")
    if end == 1 and (attempts >= 8 or fail):
        raise ValueError("Invalid deadline result")
    return {"status": END_NAMES[end], **r, "reasons": reasons}


class Observer:
    """Track only the selected entity, and reject changing terminal evidence."""

    def __init__(self, key):
        self.key = key
        self.last = None
        self.terminal = None
        self.invalid = False
        self.events = []
        self.start = time.monotonic()

    def receive(self, event):
        """Record state changes from the exact text sensor only."""
        if getattr(event, "key", None) != self.key:
            return
        if getattr(event, "missing_state", False):
            return
        try:
            result = decode(getattr(event, "state", None))
        except ValueError:
            self.invalid = True
            return
        if result == self.last:
            return
        self.last = result
        self.events.append({"elapsed_s": round(time.monotonic()-self.start, 3),
                            **result})
        if "end" in result:
            if self.terminal is not None and result != self.terminal:
                self.invalid = True
            self.terminal = result
        elif self.terminal is not None:
            self.invalid = True

    def summary(self):
        """Do not conflate a delivered outcome with successful measurements."""
        if self.invalid:
            return {"status": "INVALID_OR_CHANGED_REPORT"}
        if self.terminal is not None:
            return self.terminal
        return self.last or {"status": "NO_RECORDS"}


def arguments():
    """Require a new output and bound the read-only observation duration."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--address", required=True)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--duration", type=int, default=255)
    a = p.parse_args()
    if not 10 <= a.duration <= 300:
        p.error("duration must be 10..300 seconds")
    if a.output.exists() or not a.output.parent.is_dir():
        p.error("output must be new in an existing directory")
    return a


async def capture(args):
    """Verify exact identity, subscribe once and save a structured receipt."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        info = await client.device_info()
        if info.name != "ukraine-status-panel" or info.project_version != VERSION:
            raise RuntimeError("Unexpected device identity or version")
        entities, _ = await client.list_entities_services()
        selected = [e for e in entities
                    if isinstance(e, aioesphomeapi.TextSensorInfo)
                    and e.name == NAME]
        if len(selected) != 1:
            raise RuntimeError("Expected exactly one terminal text sensor")
        observer = Observer(selected[0].key)
        client.subscribe_states(observer.receive)
        await asyncio.sleep(args.duration)
        if not client.is_connected:
            raise RuntimeError("Native API disconnected; receipt invalid")
        return {"version": VERSION, "build": str(info.compilation_time),
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "read_only": True, "services_invoked": 0,
                "duration_s": args.duration, "events": observer.events,
                "result": observer.summary(), "optical_acceptance": False}
    finally:
        await client.disconnect()


def main():
    """Save evidence even for a valid but unsuccessful terminal outcome."""
    args = arguments()
    receipt = asyncio.run(capture(args))
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    status = receipt["result"]["status"]
    logger.info("MEMORY_TERMINAL476={} services_invoked=0", status)
    return 0 if status == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
