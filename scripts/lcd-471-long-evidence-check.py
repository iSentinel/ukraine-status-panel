#!/usr/bin/env python3
"""Validate one .471 long RGB capture; never treat counters as optical proof."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
import stat
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ("Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI")
COUNTERS = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts")
VERSION = "0.115.471-dev"


def no_duplicates(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous JSON keys."""
    record = {}
    for name, value in pairs:
        if name in record:
            raise ValueError("Duplicate JSON key")
        record[name] = value
    return record


def reject_constant(value: str) -> None:
    """Reject NaN and Infinity as non-evidence."""
    raise ValueError("Nonfinite JSON: " + value)


MAX_BYTES = 2 ** 21


def read_snapshot(path: Path) -> bytes:
    """Read one bounded regular file and reject detected mutation."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Unreadable capture") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("Untrusted capture location/size")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Capture changed during inspection")
    return raw


def parse_rows(raw: bytes) -> list[dict]:
    """Require one metadata and summary record around typed samples."""
    rows = [json.loads(line, object_pairs_hook=no_duplicates,
                       parse_constant=reject_constant)
            for line in raw.decode("utf-8").splitlines()]
    if any(type(row) is not dict for row in rows):
        raise ValueError("Capture record must be an object")
    if len(rows) < 122 or rows[0].get("kind") != "meta":
        raise ValueError("Capture metadata or sample count missing")
    if rows[-1].get("kind") != "summary":
        raise ValueError("Terminal capture summary absent")
    if any(row.get("kind") != "sample" for row in rows[1:-1]):
        raise ValueError("Unexpected middle capture record")
    return rows


def parse_capture(path: Path) -> list[dict]:
    """Keep the existing parser interface for offline consumers."""
    return parse_rows(read_snapshot(path))


def validate_meta(rows: list[dict]) -> None:
    """Check exact version, source sensor names and zero device actions."""
    meta, final = rows[0], rows[-1]
    if (meta.get("version") != VERSION or type(meta.get("services_invoked")) is not int
            or meta["services_invoked"] != 0
            or meta.get("read_only") is not True):
        raise ValueError("Wrong firmware or unsafe capture")
    sensors = meta.get("available_sensors")
    if (type(sensors) is not list or any(type(x) is not str for x in sensors)
            or set(REQUIRED + COUNTERS) - set(sensors)):
        raise ValueError("RGB or heap sensors unadvertised")
    if (final.get("status") != "PASS_NOT_OPTICAL_ACCEPTANCE"
            or type(final.get("samples")) is not int
            or final["samples"] != len(rows) - 2):
        raise ValueError("Summary/sample mismatch")


def sample_values(row: dict) -> dict:
    """Accept only finite numeric measurements and fresh required metrics."""
    values, ages = row.get("values", {}), row.get("age_s", {})
    for name in REQUIRED + COUNTERS:
        value = values.get(name)
        if type(value) not in (float, int) or not math.isfinite(value):
            raise ValueError("Missing/invalid metric " + name)
    for name in REQUIRED:
        age = ages.get(name)
        if type(age) not in (float, int) or not 0 <= age <= 40:
            raise ValueError("Missing/stale metric " + name)
    for name in COUNTERS:
        if values[name] < 0 or values[name] != int(values[name]):
            raise ValueError("Invalid RGB counter")
    return values


def timestamps(rows: list[dict]) -> tuple[float, float]:
    """Ensure UTC capture times strictly increase and have bounded gaps."""
    times = []
    for row in rows[1:-1]:
        timestamp = datetime.fromisoformat(row["timestamp_utc"])
        if timestamp.utcoffset() != timezone.utc.utcoffset(timestamp):
            raise ValueError("Timestamp is not UTC")
        times.append(timestamp)
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    if not gaps or not all(0 < gap <= 8 for gap in gaps):
        raise ValueError("Missing, reversed or excessive sample gap")
    elapsed = (times[-1] - times[0]).total_seconds()
    if elapsed < 600 or len(times) < 120:
        raise ValueError("Capture shorter than 600s/120 samples")
    return elapsed, max(gaps)


def analyse(path: Path) -> dict:
    """Quantify stability, but keep real visual approval permanently separate."""
    raw = read_snapshot(path)
    rows = parse_rows(raw)
    validate_meta(rows)
    sample = [sample_values(row) for row in rows[1:-1]]
    elapsed, max_gap = timestamps(rows)
    uptimes = [item["Uptime"] for item in sample]
    if (not all(a <= b for a, b in zip(uptimes, uptimes[1:]))
            or uptimes[-1] - uptimes[0] < 580):
        raise ValueError("Uptime decreased or the timeline stopped")
    counts = {key: [item[key] for item in sample] for key in COUNTERS}
    if any(a > b for values in counts.values()
           for a, b in zip(values, values[1:])):
        raise ValueError("RGB counter decreased unexpectedly")
    rgb_clean = all(all(value == 0 for value in values)
                    for values in counts.values())
    digest = sha256(raw).hexdigest()
    return {
        "status": ("READONLY_TELEMETRY_PASS_NOT_OPTICAL_ACCEPTANCE" if rgb_clean
                   else "RGB_COUNTER_ACTIVITY_REQUIRES_REVIEW"),
        "version": VERSION, "samples": len(sample),
        "capture_seconds": elapsed, "max_gap_s": max_gap,
        "raw_sha256": digest,
        "rgb_delta": {key: series[-1] - series[0]
                      for key, series in counts.items()},
        "rgb_final": {key: series[-1] for key, series in counts.items()},
        "heap_min_bytes": min(item["Free Heap"] for item in sample),
        "psram_min_bytes": min(item["Free PSRAM"] for item in sample),
        "pages": sorted({item["LCD Logical Page Index"] for item in sample
                         if "LCD Logical Page Index" in item}),
        "services_invoked": 0, "optical_proven": False,
        "uart_proven": False, "gt911_proven": False,
    }


def readiness(report: dict) -> dict:
    """Pass only real telemetry to the existing fail-closed readiness gate."""
    model = runpy.run_path(str(ROOT / "scripts/lcd-flicker-evidence-readiness.py"))
    baseline = {
        "sample_count": report["samples"], "capture_seconds": report["capture_seconds"],
        "max_gap_s": report["max_gap_s"],
        "lcd_frame_completion_counters_installed": False,
        "physical_lcd_visual_flicker_accepted": False,
        "physical_panel_version": VERSION, "trace_sha256": report["raw_sha256"]}
    analysis = {"capture_completed": True, "version": VERSION,
                "raw_sha256": report["raw_sha256"]}
    result = model["assess"](baseline, analysis, {}, telemetry_sha256=report["raw_sha256"])
    if result["status"] != "NO_GO" or result["may_accept_firmware"] is not False:
        raise ValueError("Fail-closed optical approval gate unexpectedly cleared")
    return result


def save_report(path: Path, report: dict) -> None:
    """Publish a new private report without replacing existing evidence."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def main() -> None:
    """Inspect a real capture offline and write one exclusive report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Output already exists")
    report = analyse(args.raw)
    report["formal_readiness"] = readiness(report)
    save_report(args.output, report)
    logger.info("LONG471_VALIDATE=PASS samples={} seconds={} formal={}",
                report["samples"], report["capture_seconds"],
                report["formal_readiness"]["status"])


if __name__ == "__main__":
    main()
