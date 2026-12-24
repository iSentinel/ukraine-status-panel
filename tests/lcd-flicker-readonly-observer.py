#!/usr/bin/env python3
"""Capture low-rate, read-only ESP32 diagnostics for LCD flicker correlation."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import time
from typing import Any, Callable, Iterable, TextIO

from loguru import logger

from history_native_api_common import build_client, verify_device


ROOT = Path(__file__).resolve().parents[1]
BASELINE_METRICS = (
    "Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI",
    "Panel Loop Stack Headroom", "Panel Battery Voltage",
    "Alert Accepted Frames", "Alert Rejected Frames", "Alert Data Age",
)
QA_REFRESH_METRICS = (
    "QA LCD Handlers", "QA LCD Render Attempts",
    "QA LCD Render Completed", "QA LCD Render Missing Ready",
    "QA LCD Slow Handlers", "QA LCD Max Handler Duration",
)
METRICS = BASELINE_METRICS + QA_REFRESH_METRICS
REQUIRED = {"Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI"}


def qa_capabilities(entities: Iterable[str]) -> dict:
    """Mark optional QA counters without requiring them on production."""
    names = set(entities)
    found = sorted(names.intersection(QA_REFRESH_METRICS))
    return {
        "optional_qa_refresh_metrics": found,
        "qa_refresh_telemetry_complete": len(found) == len(QA_REFRESH_METRICS),
        "no_display_frame_counters": not bool(found),
    }


def get_args() -> argparse.Namespace:
    """Require a bounded capture and a new output file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default=os.environ.get(
        "USP_ADDRESS", "192.0.2.209"))
    parser.add_argument("--config", type=Path, default=(
        ROOT / "firmware/ukraine-status-panel.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--max-age", type=int, default=30)
    args = parser.parse_args()
    if not 5 <= args.duration <= 900 or not 2 <= args.interval <= 60:
        parser.error("duration must be 5..900 s; interval 2..60 s")
    if not 15 <= args.max_age <= 300:
        parser.error("--max-age must be 15..300 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must not exist and parent directory must exist")
    return args


def approved_keys(entities: Iterable[Any]) -> dict[int, str]:
    """Reject ambiguous keys or duplicate names before subscribing."""
    result, seen = {}, set()
    for entity in entities:
        key, name = entity.key, entity.name
        if type(key) is not int or key in seen:
            raise ValueError("Ambiguous telemetry entity key")
        seen.add(key)
        if name not in METRICS:
            continue
        if name in result.values():
            raise ValueError("Ambiguous telemetry metric name")
        result[key] = name
    if not REQUIRED.issubset(result.values()):
        raise ValueError("Required telemetry entities unavailable")
    return result


def numeric_state(state: Any) -> float | None:
    """Accept bounded finite numeric values, never boolean states."""
    raw = getattr(state, "state", None)
    if type(raw) not in (int, float, str):
        return None
    if type(raw) is str and len(raw) > 64:
        return None
    try:
        number = float(raw)
    except (ValueError, TypeError, OverflowError):
        return None
    if not math.isfinite(number) or abs(number) > 1e100:
        return None
    return number


def build_callback(key_names: dict[int, str], values: dict,
                   updated: dict, ready: asyncio.Event) -> Callable:
    """Save only approved numeric fields from a Native API subscription."""
    def on_state(state: Any) -> None:
        """Ignore unknown entities and invalid numeric data."""
        key = getattr(state, "key", None)
        if type(key) is not int:
            return
        name = key_names.get(key)
        if name not in METRICS:
            return
        number = numeric_state(state)
        if number is None:
            return
        values[name] = number
        updated[name] = time.monotonic()
        if REQUIRED.issubset(values):
            ready.set()
    return on_state


def snapshot(values: dict, updated: dict) -> dict:
    """Include age so unchanged cached values cannot masquerade as fresh."""
    now = time.monotonic()
    return {
        "kind": "sample",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "values": dict(values),
        "age_s": {name: round(now - tick, 2)
                  for name, tick in updated.items()},
        "missing": sorted(set(METRICS) - set(values)),
    }


def append_record(output: TextIO, record: dict) -> None:
    """Write one independent JSON line and flush it immediately."""
    output.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    output.flush()


def capture_health(client: Any, updated: dict, max_age: int) -> str | None:
    """Reject disconnected or stale required telemetry before writing."""
    if not client.is_connected:
        return "NATIVE_API_DISCONNECTED"
    now = time.monotonic()
    if any(name not in updated or not 0 <= now - updated[name] <= max_age
           for name in REQUIRED):
        return "REQUIRED_METRIC_STALE"
    return None


async def sample_loop(args: Any, client: Any, output: TextIO,
                      values: dict, updated: dict) -> int:
    """Capture bounded snapshots and terminate on loss of live data."""
    deadline = time.monotonic() + args.duration
    count = 0
    while True:
        reason = capture_health(client, updated, args.max_age)
        if reason is not None:
            append_record(output, {
                "kind": "interruption", "reason": reason,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "samples_saved": count,
            })
            raise RuntimeError(reason)
        append_record(output, snapshot(values, updated))
        count += 1
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        await asyncio.sleep(min(args.interval, remaining))
    append_record(output, {"kind": "summary", "samples": count,
                           "status": "CAPTURED_NOT_FLICKER_ACCEPTANCE"})
    return count


async def collect(args: argparse.Namespace, output: TextIO) -> None:
    """Subscribe once, sample local cache and never call device actions."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    try:
        await verify_device(client, args.config)
        info = await client.device_info()
        entities, services = await client.list_entities_services()
        if services:
            raise RuntimeError("Unexpected custom actions on production API")
        by_key = approved_keys(entities)
        values, updated, ready = {}, {}, asyncio.Event()
        client.subscribe_states(build_callback(by_key, values, updated, ready))
        await asyncio.wait_for(ready.wait(), timeout=20)
        append_record(output, {
            "kind": "meta", "version": info.project_version,
            "metrics": list(METRICS), "read_only": True,
            **qa_capabilities(by_key.values()),
        })
        count = await sample_loop(args, client, output, values, updated)
        logger.info("LCD_OBSERVER=PASS samples={} version={}",
                    count, info.project_version)
    finally:
        await client.disconnect()


def open_capture(path: Path) -> TextIO:
    """Open a private, exclusive diagnostic output before any contact."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(fd, "w", encoding="utf-8")


def main() -> None:
    """Create a non-overwriting JSONL diagnostic capture."""
    args = get_args()
    with open_capture(args.output) as output:
        asyncio.run(collect(args, output))


if __name__ == "__main__":
    main()
