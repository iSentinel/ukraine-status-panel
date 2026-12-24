#!/usr/bin/env python3
"""Summarize saved ESP32 UART LVGL timing without claiming visual acceptance."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
import os
import stat
from pathlib import Path
import re
from statistics import median

from loguru import logger


MAX_LOG_BYTES = 16 * 1024 * 1024
MAX_LOGS = 8
MAX_LINE = 65536

ANSI = re.compile(r"\x1b\[[0-9;]*m")
FIELDS = re.compile(r"([A-Za-z_]+)=([^\s]+)")
MARKERS = (
    "Guru Meditation", "Task watchdog", "Brownout detector",
    "frame timeout", "RGB frame sync restart failed",
)
EVENTS = (
    "LVGL_REFRESH_PROFILE", "LVGL_FLUSH_WAIT_PROFILE",
    "LVGL_FLUSH_SUBMIT_PROFILE",
)


LIMITATIONS = (
    "Profiler logs first frames and rate-limited slow samples, "
    "not every frame. UART logs lack human flicker timestamps. "
    "Slow startup is not proof of later visible flicker."
)


def arguments() -> argparse.Namespace:
    """Require one or more existing logs and a new output file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= len(args.log) <= MAX_LOGS:
        parser.error("Too many input logs")
    if not all(path.is_file() for path in args.log):
        parser.error("Every --log must be an existing file")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("--output must be new, with an existing directory")
    return args


def line_record(line: str) -> dict | None:
    """Extract one named UART event while discarding ANSI colour codes."""
    if len(line) > MAX_LINE:
        return None
    clean = ANSI.sub("", line)
    for event in EVENTS:
        if event not in clean:
            continue
        tail = clean.split(event, 1)[1]
        pairs = FIELDS.findall(tail)
        fields = dict(pairs)
        if len(fields) != len(pairs):
            return None
        if "seq" not in fields:
            return None
        try:
            values = {name: int(fields[name]) for name in (
                "seq", "handler_ms", "pre_ms", "render_ms",
                "wait_ms", "submit_ms") if name in fields}
        except ValueError:
            return None
        if any(not 0 <= value <= 0xffffffff for value in values.values()):
            return None
        values.update({key: fields[key] for key in (
            "ready_seen", "complete", "ok", "render_seen")
            if key in fields})
        return {"event": event, **values}
    return None


def source_bytes(path: Path) -> bytes:
    """Read one bounded regular file, refusing final symlinks and FIFOs."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Unreadable saved log") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_LOG_BYTES:
            raise ValueError("Invalid saved log size or type")
        with os.fdopen(os.dup(fd), "rb") as source:
            raw = source.read(MAX_LOG_BYTES + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or len(raw) > MAX_LOG_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Saved log changed during read")
        return raw
    finally:
        os.close(fd)


def read_log(path: Path) -> dict:
    """Read saved UART only; do not open a serial device."""
    payload = source_bytes(path)
    raw = payload.decode("utf-8", errors="replace")
    entries = [line_record(line) for line in raw.splitlines()]
    records = [entry for entry in entries if entry is not None]
    clean = ANSI.sub("", raw)
    crashes = {marker: clean.lower().count(marker.lower())
               for marker in MARKERS}
    return {"file": str(path), "bytes": len(payload),
            "sha256": sha256(payload).hexdigest(),
            "records": records, "critical_marker_counts": crashes}


def percentile(values: list[int], percent: int) -> int | None:
    """Use nearest-rank percentile for deliberately sparse UART samples."""
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(len(ordered) * percent / 100) - 1)
    return ordered[index]


def distribution(values: list[int]) -> dict:
    """Describe observed samples, not all actual physical frame intervals."""
    if not values:
        return {"count": 0}
    return {"count": len(values), "min": min(values),
            "median": median(values), "p95": percentile(values, 95),
            "p99": percentile(values, 99), "max": max(values),
            "over_50ms": sum(value > 50 for value in values),
            "over_100ms": sum(value > 100 for value in values),
            "over_300ms": sum(value > 300 for value in values)}


def refresh_stats(profiles: list[dict]) -> dict:
    """Compare cold start with post-start sampled refresh timing."""
    cold = [row["handler_ms"] for row in profiles
            if row["seq"] < 8 and "handler_ms" in row]
    live = [row["handler_ms"] for row in profiles
            if row["seq"] >= 8 and "handler_ms" in row]
    return {"startup_handler_ms": distribution(cold),
            "runtime_handler_ms": distribution(live)}


def summarize(logs: list[dict]) -> dict:
    """Separate initial frame startup from subsequent sampled refreshes."""
    records = [record for log in logs for record in log["records"]]
    profiles = [item for item in records
                if item["event"] == "LVGL_REFRESH_PROFILE"]
    waits = [item for item in records
             if item["event"] == "LVGL_FLUSH_WAIT_PROFILE"]
    submits = [item for item in records
               if item["event"] == "LVGL_FLUSH_SUBMIT_PROFILE"]
    runtime = [row for row in profiles if row["seq"] >= 8]
    return {
        "status": "UART_SAMPLED_TIMINGS_NOT_VISUAL_ACCEPTANCE",
        "files": len(logs), "file_evidence": [{
            "file": row["file"], "bytes": row["bytes"],
            "sha256": row["sha256"],
            "event_rows": len(row["records"]),
            "critical_marker_counts": row["critical_marker_counts"],
        } for row in logs],
        "profiles": len(profiles),
        **refresh_stats(profiles),
        "flush_wait_ms": distribution([
            row["wait_ms"] for row in waits if "wait_ms" in row]),
        "flush_submit_ms": distribution([
            row["submit_ms"] for row in submits if "submit_ms" in row]),
        "flush_wait_incomplete": sum(row.get("complete") != "YES"
                                     for row in waits),
        "flush_submit_failed": sum(row.get("ok") != "YES"
                                   for row in submits),
        "profiles_without_ready": sum(row.get("ready_seen") == "NO"
                                      for row in profiles),
        "profiles_ready_unknown": sum(row.get("ready_seen") not in
                                      {"YES", "NO"} for row in profiles),
        "worst_runtime_profiles": sorted(runtime,
            key=lambda row: row.get("handler_ms", 0),
            reverse=True)[:8],
        "limitations": LIMITATIONS,
    }


def main() -> int:
    """Produce an independent report from pre-existing UART recordings."""
    args = arguments()
    try:
        result = summarize([read_log(path) for path in args.log])
        raw = (json.dumps(result, ensure_ascii=False, indent=2,
                          allow_nan=False) + "\n").encode("utf-8")
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as sink:
            sink.write(raw)
            sink.flush()
            os.fsync(sink.fileno())
    except (OSError, ValueError, OverflowError):
        logger.error("UART_LCD_ANALYSIS=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("UART_LCD_ANALYSIS=PASS profiles={} logs={}",
                result["profiles"], result["files"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
