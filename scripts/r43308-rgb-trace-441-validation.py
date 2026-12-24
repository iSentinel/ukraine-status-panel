#!/usr/bin/env python3
"""Validate a completed version-pinned RGB trace without accepting the LCD."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path

from loguru import logger


NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def read(path: Path) -> list:
    """Refuse symlinked, truncated or unbounded hardware evidence."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 2**20:
        raise ValueError("Missing or unsafe raw LCD trace")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not 122 <= len(rows) <= 225:
        raise ValueError("LCD 10-minute sampling is incomplete")
    return rows


def utc_stamp(value: str) -> datetime:
    """Require a real UTC timestamp rather than an ambiguous local time."""
    if not isinstance(value, str):
        raise ValueError("LCD sample has no timestamp")
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if instant.utcoffset() != timezone.utc.utcoffset(instant):
        raise ValueError("LCD sample timestamp not in UTC")
    return instant


def finite(value: object, name: str, ceiling: float) -> float:
    """Reject malformed, negative or stale diagnostics before analysis."""
    if type(value) not in (int, float):
        raise ValueError("Non-numeric LCD diagnostic: " + name)
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= ceiling:
        raise ValueError("Invalid LCD diagnostic: " + name)
    return number


def samples(rows: list) -> dict:
    """Verify each five-second metric is fresh and counters never roll back."""
    stream = rows[1:-1]
    if len(stream) < 120:
        raise ValueError("Fewer than 120 LCD samples")
    counts = {name: [] for name in NAMES}
    dates = []
    for row in stream:
        if row.get("kind") != "sample":
            raise ValueError("Unexpected LCD stream record")
        dates.append(utc_stamp(row.get("timestamp_utc")))
        if set(row.get("values", {})) != set(NAMES):
            raise ValueError("Missing or extra LCD diagnostic")
        for name in NAMES:
            counts[name].append(finite(
                row["values"][name], name,
                127 if name == NAMES[2] else 4294967295))
            finite(row.get("age_s", {}).get(name), "age_s", 120)
    gaps = [(b - a).total_seconds() for a, b in zip(dates, dates[1:])]
    if not gaps or min(gaps) <= 0 or max(gaps) > 8:
        raise ValueError("LCD telemetry cadence was interrupted")
    for name in NAMES[:2]:
        values = counts[name]
        if any(right < left for left, right in zip(values, values[1:])):
            raise ValueError("LCD RGB counter reset during capture")
    duration = (dates[-1] - dates[0]).total_seconds()
    if duration < 590:
        raise ValueError("LCD sample window shorter than 10 minutes")
    return {"sample_count": len(stream), "capture_seconds": duration,
            "max_gap_seconds": max(gaps), "unique_page_indices":
                sorted(set(counts[NAMES[2]])), "ranges":
                {name: [min(values), max(values)]
                 for name, values in counts.items()}}


def analyse(rows: list, expected: str) -> dict:
    """Separate source integrity from missing optical/hardware acceptance."""
    meta, footer = rows[0], rows[-1]
    if (meta.get("kind") != "meta" or meta.get("schema") != 1
            or meta.get("version") != expected
            or meta.get("source") != "native_api_readonly"
            or meta.get("native_identity_checked") is not True
            or meta.get("read_only") is not True):
        raise ValueError("LCD physical identity/trace provenance changed")
    measures = samples(rows)
    if (footer.get("kind") != "summary"
            or footer.get("status") != "CAPTURED_NOT_VISUAL_ACCEPTANCE"
            or footer.get("read_only") is not True
            or footer.get("samples") != measures["sample_count"]):
        raise ValueError("LCD sample footer missing or inconsistent")
    return {
        "status": "RGB_TRACE_PASS_LCD_PHYSICAL_ACCEPTANCE_NO_GO",
        "panel_version": expected, **measures,
        "scope": "read_only_RGB_counters_and_logical_page_index",
        "lcd_frame_confirmation_counters_installed": False,
        "uart_same_version_verified": False,
        "optical_flicker_owner_accepted": False,
        "physical_frame_trace_complete": False,
        "ota_attempts": 0, "release_go": False,
    }


def main() -> None:
    """Hash a completed trace and write an exclusive NO_GO report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--expected-version", default="0.115.441-dev")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = analyse(read(args.trace), args.expected_version)
    report["trace_sha256"] = sha256(args.trace.read_bytes()).hexdigest()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new with an existing parent")
    with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                          os.O_WRONLY, 0o600), "w") as out:
        json.dump(report, out, indent=2, ensure_ascii=False)
        out.write("\n")
    logger.info("LCD_441_TRACE={} samples={} release=NO_GO",
                report["status"], report["sample_count"])


if __name__ == "__main__":
    main()
