#!/usr/bin/env python3
"""Observe .474 boot through one authenticated read-only Native API session."""

import argparse
import asyncio
from datetime import datetime, timezone
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import time

import aioesphomeapi as api
from loguru import logger

from history_native_api_common import build_client


def local_module(name):
    """Load the adjacent reviewed QA helper without importing a device client."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reader = local_module("memory-terminal474-readonly")
gate = local_module("memory-terminal474-boot-gate")
REQUIRED = ("Uptime", *gate.RGB)
OPTIONAL = ("Free Heap", "Internal Heap Free", "Internal Heap Largest Block",
            "Internal DMA Largest Block", "Free PSRAM",
            "Panel Loop Stack Headroom", "LCD Logical Page Index")
LOG_FIELDS = (
    'admission',
    'status',
    'captured',
    'start_us',
    'end_us',
    'internal_done',
    'dma_done',
    'psram_done',
    'page_epoch',
    'page_after',
    'late_before',
    'late_after',
    'restart_before',
    'restart_after',
    'internal_free',
    'internal_largest',
    'dma_free',
    'dma_largest',
    'psram_free',
    'psram_largest',
)
LOG = re.compile(r"MEMORY_WINDOW474 " +
                 " ".join(fr"{key}=([0-9]{{1,20}})" for key in LOG_FIELDS))


class Collector:
    """Keep only allowlisted numeric state and bounded diagnostic records."""

    def __init__(self, numeric, terminal_key):
        self.numeric = numeric
        self.reader = reader.Observer(terminal_key)
        self.values = {}
        self.received = {}
        self.logs = []
        self.log_rejected = 0
        self.log_overflow = False
        self.started = time.monotonic()

    def state(self, event):
        """Reject missing, invalid, or foreign state without retaining secrets."""
        self.reader.receive(event)
        name = self.numeric.get(getattr(event, "key", None))
        if not name:
            return
        value = getattr(event, "state", None)
        if getattr(event, "missing_state", False) or not gate.number(value):
            self.values.pop(name, None)
            self.received.pop(name, None)
            return
        self.values[name] = value
        self.received[name] = time.monotonic()

    def log(self, event):
        """Keep exact diagnostic marker records only; never raw device logs."""
        msg = getattr(event, "message", "")
        if isinstance(msg, bytes):
            msg = msg.decode("utf-8", "replace")
        if "MEMORY_WINDOW474 " not in msg:
            return
        text = msg.split("MEMORY_WINDOW474 ", 1)[1].strip()
        text = re.sub(r"\x1b\[[0-9;]*m", "", text)
        text = "MEMORY_WINDOW474 " + text
        if not LOG.fullmatch(text):
            self.log_rejected += 1
        elif len(self.logs) >= 32:
            self.log_overflow = True
        else:
            self.logs.append({"elapsed_s": round(time.monotonic()-self.started, 3),
                              "record": text})

    def sample(self):
        """Use receipt ages, not the independently published sensor time."""
        now = time.monotonic()
        ages = {k: round(now-v, 3) for k, v in self.received.items()}
        fresh = {k: v for k, v in self.values.items() if ages[k] <= 40}
        return {"elapsed_s": round(now-self.started, 3),
                "uptime_s": fresh.get("Uptime"),
                "rgb": {k: fresh[k] for k in gate.RGB if k in fresh},
                "values": fresh, "receipt_age_s": ages}


async def connect(args):
    """Bound read-only identity polling after a separately authorized OTA."""
    deadline = time.monotonic() + 85
    while time.monotonic() < deadline:
        client = build_client(args.config, args.address)
        try:
            await asyncio.wait_for(client.connect(login=True), 7)
            info = await asyncio.wait_for(client.device_info(), 5)
            if info.name == "ukraine-status-panel" and info.project_version == reader.VERSION:
                return client, info
        except Exception:
            pass
        try:
            await client.disconnect()
        except Exception:
            pass
        await asyncio.sleep(2)
    raise RuntimeError("Expected .474 identity not observed; never repeat OTA")


def select_entities(entities):
    """Require unique exact diagnostic names and numeric sensor types."""
    numeric = {}
    terminal = [e.key for e in entities if isinstance(e, api.TextSensorInfo)
                and e.name == reader.NAME]
    for e in entities:
        if isinstance(e, api.SensorInfo) and e.name in REQUIRED + OPTIONAL:
            if e.name in numeric.values() or e.key in numeric:
                raise RuntimeError("Duplicate numeric diagnostic")
            numeric[e.key] = e.name
    if len(terminal) != 1 or any(k not in numeric.values() for k in REQUIRED):
        raise RuntimeError("Required diagnostic entity missing or duplicated")
    if terminal[0] in numeric:
        raise RuntimeError("Terminal and numeric key collision")
    return numeric, terminal[0]


async def observe(client, collector, duration):
    """Retain partial evidence on disconnect; never reconnect mid-window."""
    samples = []
    start = time.monotonic()
    while True:
        if not client.is_connected:
            return samples, "DISCONNECTED"
        sample = collector.sample()
        if samples or (sample["uptime_s"] is not None
                       and len(sample["rgb"]) == len(gate.RGB)):
            samples.append(sample)
        remaining = duration - (time.monotonic()-start)
        if remaining <= 0:
            return samples, "COMPLETED"
        await asyncio.sleep(min(5, remaining))


async def capture(args):
    """Combine terminal, numeric states and logs in one verified session."""
    client, info = await connect(args)
    stop = None
    try:
        entities, _ = await client.list_entities_services()
        collector = Collector(*select_entities(entities))
        stop = client.subscribe_logs(collector.log,
            log_level=api.LogLevel.LOG_LEVEL_INFO, dump_config=False)
        client.subscribe_states(collector.state)
        samples, status = await observe(client, collector, args.duration)
        data = {"version": reader.VERSION, "build": str(info.compilation_time),
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "read_only": True, "services_invoked": 0,
                "session_status": status, "samples": samples,
                "terminal": collector.reader.summary(),
                "terminal_events": collector.reader.events,
                "memory_logs": collector.logs,
                "log_rejected": collector.log_rejected,
                "log_overflow": collector.log_overflow}
        data["verdict"] = gate.evaluate(data)
        if status != "COMPLETED":
            data["verdict"]["measurement_pass"] = False
        return data
    finally:
        if stop:
            stop()
        await client.disconnect()


def main():
    """Write one private receipt; no OTA, reset or device service invocation."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--address", required=True)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--duration", type=int, default=255)
    args = p.parse_args()
    if not 255 <= args.duration <= 300:
        p.error("duration must be 255..300 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        p.error("output must be new in an existing directory")
    data = asyncio.run(capture(args))
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("BOOT_CAPTURE474={} terminal={} measurement={}",
                data["session_status"], data["terminal"]["status"],
                data["verdict"]["measurement_pass"])
    return 0 if data["verdict"]["measurement_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
