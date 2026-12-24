#!/usr/bin/env python3
"""Capture bounded ESP32 Native API log metadata without opening USB-UART."""

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time

from aioesphomeapi import LogLevel
from loguru import logger

from history_native_api_common import build_client, verify_device


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "firmware/ukraine-status-panel-silhouettes-production-0.115.441-dev.yaml"
PATTERNS = {
    "lcd_rgb": re.compile(r"RGB|LVGL|flush|frame", re.I),
    "touch": re.compile(r"GT911|touch|swipe|transition", re.I),
    "dma": re.compile(r"DMA|callback", re.I),
    "watchdog": re.compile(r"watchdog|panic|Guru Meditation|abort", re.I),
    "brownout": re.compile(r"brownout|voltage drop", re.I),
    "sht": re.compile(r"SHT4x|Sensirion", re.I),
}


def options():
    """Require a new private report and a bounded network observation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default="192.0.2.209")
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--duration", type=int, default=90)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 30 <= args.duration <= 180:
        parser.error("Duration must be 30..180 seconds")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new and its parent must exist")
    return args


def text_of(entry) -> str:
    """Decode one log message without printing user configuration."""
    value = getattr(entry, "message", b"")
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def callback_state(key, uptime, state):
    """Record only Uptime sensor values and never invoke device actions."""
    if getattr(state, "key", None) != key:
        return
    try:
        number = float(getattr(state, "state"))
    except (ValueError, TypeError):
        return
    if 0 <= number < 1e10:
        uptime.append(number)


def callback_log(counts, digest, captured, entry):
    """Keep categorized counts and hashes, no sensitive raw log text."""
    text = text_of(entry)[:8192]
    digest.update(text.encode("utf-8", "replace"))
    counts["total"] += 1
    matched = [name for name, regex in PATTERNS.items() if regex.search(text)]
    for name in matched:
        counts[name] += 1
    if matched and len(captured) < 200:
        captured.append({
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "categories": matched,
            "sha256": sha256(text.encode("utf-8")).hexdigest(),
            "bytes": len(text),
        })


def report(start, counts, digest, matched, uptimes) -> dict:
    """Keep source version, event counts, uptime and explicit NO_GO."""
    return {
        "status": "NATIVE_API_INFO_LOGS_CAPTURED_NOT_LCD_ACCEPTANCE",
        "start_version": "0.115.441-dev",
        "duration_seconds": round(time.monotonic() - start, 3),
        "total_logs_seen": counts.get("total", 0),
        "category_counts": {k: counts.get(k, 0) for k in PATTERNS},
        "matched_log_metadata": matched,
        "log_stream_sha256": digest.hexdigest(),
        "uptime_first": uptimes[0] if uptimes else None,
        "uptime_last": uptimes[-1] if uptimes else None,
        "uptime_samples": len(uptimes),
        "uptime_reset_observed": any(
            newer < older for older, newer in zip(uptimes, uptimes[1:])),
        "uart_opened": False, "hardware_frame_confirmed": False,
        "owner_visual_acceptance": False, "ota_attempts": 0,
        "release_go": False,
    }


async def collect(args) -> dict:
    """Subscribe to INFO logs after exact .441 device authentication."""
    client = build_client(args.config, args.address)
    await client.connect(login=True)
    stop_logs = None
    try:
        await verify_device(client, args.config)
        entities, _services = await client.list_entities_services()
        uptime_entity = next((e for e in entities if e.name == "Uptime"), None)
        uptimes = []
        if uptime_entity is not None:
            client.subscribe_states(
                lambda state: callback_state(uptime_entity.key, uptimes, state))
        digest, counts, matched = sha256(), Counter(), []
        stop_logs = client.subscribe_logs(
            lambda entry: callback_log(counts, digest, matched, entry),
            log_level=LogLevel.LOG_LEVEL_INFO, dump_config=False)
        start = time.monotonic()
        while time.monotonic() - start < args.duration:
            await asyncio.sleep(2)
            if not client.is_connected:
                raise RuntimeError("Native API disconnected during log capture")
        return report(start, counts, digest, matched, uptimes)
    finally:
        if stop_logs is not None:
            stop_logs()
        await client.disconnect()


def main():
    """Save one source-tagged private JSON proof without image or OTA."""
    args = options()
    result = asyncio.run(collect(args))
    result["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("R43308_NATIVE_LOG_441=PASS count={} reset={} "
                "release=NO_GO uart_opened=False",
                result["total_logs_seen"], result["uptime_reset_observed"])


if __name__ == "__main__":
    main()
