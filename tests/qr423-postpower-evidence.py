#!/usr/bin/env python3
"""Validate QR423 post-power RGB snapshots without claiming optical proof."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
import os
import stat
from pathlib import Path

from loguru import logger


VERSION = "0.115.423-dev"
REQUIRED = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
            "LCD Logical Page Index", "Uptime")


MAX_BYTES = 2_000_000


def unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    """Reject duplicate evidence keys at every nesting level."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evidence key")
        result[key] = value
    return result


def finite_float(value: str) -> float:
    """Reject exponent overflow in all parsed evidence fields."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite evidence number")
    return number


def reject_constant(value: str) -> None:
    """Reject nonstandard JSON numeric constants."""
    raise ValueError("Nonfinite evidence number")


def read_snapshot(path: Path) -> bytes:
    """Read bounded regular bytes and reject detected concurrent mutation."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Unreadable evidence") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("Unsafe or oversized evidence")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > MAX_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Evidence changed during read")
    return raw


def parse_capture(path: Path) -> tuple[bytes, list[dict]]:
    """Bind strict JSONL parsing to a single checked snapshot."""
    raw = read_snapshot(path)
    rows = [json.loads(line, object_pairs_hook=unique_pairs,
                       parse_float=finite_float, parse_constant=reject_constant)
            for line in raw.decode("utf-8").splitlines()]
    return raw, rows


def checked_time(value: object) -> datetime:
    """Require an aware timestamp, never infer the local timezone."""
    if type(value) is not str or len(value) > 48:
        raise ValueError("Missing sample timestamp")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Timezone-naive sample")
    return parsed


def checked_number(values: dict, name: str) -> float:
    """Reject invalid numeric states and forged counter values."""
    value = values.get(name)
    if type(value) not in (int, float) or not -1e100 <= value <= 1e100:
        raise ValueError(f"Missing or invalid {name}")
    if name in REQUIRED[:3]:
        limit = 127 if name == REQUIRED[2] else 2**24 - 1
        if not 0 <= value <= limit or int(value) != value:
            raise ValueError(f"Out-of-range {name}")
    if name == "Uptime" and value < 0:
        raise ValueError("Negative device uptime")
    return float(value)


def checked_sample(row: dict) -> tuple[datetime, dict]:
    """Read exact permitted RGB/uptime values and their freshness ages."""
    if not isinstance(row, dict) or row.get("kind") != "sample":
        raise ValueError("Invalid RGB sample row")
    values, ages = row.get("values"), row.get("age_seconds")
    if not isinstance(values, dict) or not isinstance(ages, dict):
        raise ValueError("Missing values or freshness")
    current = {name: checked_number(values, name) for name in REQUIRED}
    for name in REQUIRED:
        age = ages.get(name)
        if (type(age) not in (int, float)
                or not 0 <= age <= 45):
            raise ValueError("Missing, stale or invalid RGB sensor age")
    return checked_time(row.get("utc")), current


def validate(rows: list[dict]) -> dict:
    """Reject gaps, resets, counter increments and forged approval."""
    if not isinstance(rows, list) or len(rows) < 12:
        raise ValueError("Incomplete 60-second telemetry")
    if any(type(row) is not dict for row in rows):
        raise ValueError("Invalid capture record")
    meta, *middle, footer = rows
    if (meta.get("kind") != "meta" or meta.get("firmware") != VERSION
            or meta.get("read_only") is not True
            or type(meta.get("services_invoked")) is not int
            or meta["services_invoked"] != 0
            or type(meta.get("service_definitions_ignored")) is not int
            or meta["service_definitions_ignored"] < 0):
        raise ValueError("Unsafe or invalid RGB metadata")
    if (footer.get("kind") != "summary"
            or footer.get("status") != "PASS_TELEMETRY_NOT_OPTICAL"
            or type(footer.get("api_service_calls")) is not int
            or footer["api_service_calls"] != 0
            or type(footer.get("samples")) is not int
            or footer.get("samples") != len(middle)):
        raise ValueError("Invalid RGB capture footer")
    checked = [checked_sample(row) for row in middle]
    return analyze(checked, meta)


def analyze(checked: list[tuple[datetime, dict]], meta: dict) -> dict:
    """Classify sample continuity without manufacturing display evidence."""
    times = [pair[0] for pair in checked]
    states = [pair[1] for pair in checked]
    gaps = [(right - left).total_seconds()
            for left, right in zip(times, times[1:])]
    span = (times[-1] - times[0]).total_seconds()
    if not 50 <= span <= 130 or any(not 0 < gap <= 12 for gap in gaps):
        raise ValueError("Missing or irregular RGB observation interval")
    for name in REQUIRED[:2] + ("Uptime",):
        values = [state[name] for state in states]
        if any(right < left for left, right in zip(values, values[1:])):
            raise ValueError("Counter rollback or reboot detected")
    for name in REQUIRED[:2]:
        if states[-1][name] != states[0][name]:
            raise ValueError("RGB failure counter incremented")
    uptime_span = states[-1]["Uptime"] - states[0]["Uptime"]
    if abs(uptime_span - span) > 15:
        raise ValueError("Uptime progression inconsistent with sample times")
    page_changes = sum(right[REQUIRED[2]] != left[REQUIRED[2]]
                       for left, right in zip(states, states[1:]))
    return {"status": "PASS_TELEMETRY_NOT_OPTICAL",
            "firmware": VERSION, "samples": len(checked),
            "duration_seconds": round(span, 3),
            "max_sample_gap_seconds": round(max(gaps), 3),
            "rgb_late_delta": 0, "rgb_hard_restart_delta": 0,
            "uptime_start": states[0]["Uptime"],
            "uptime_end": states[-1]["Uptime"],
            "sampled_page_changes": page_changes,
            "service_definitions_ignored":
                meta["service_definitions_ignored"],
            "api_service_calls": 0,
            "no_optical_or_touch_acceptance": True,
            "formal_release_approved": False}


def main() -> None:
    """Validate saved JSONL and write an exclusive private report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if (not args.input.is_file() or args.input.is_symlink()
            or args.input.stat().st_size > 2_000_000
            or args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Unsafe input or existing output")
    raw, rows = parse_capture(args.input)
    result = validate(rows)
    result["input_sha256"] = sha256(raw).hexdigest()
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR423_RGB_EVIDENCE=PASS samples={} optical=False",
                result["samples"])


if __name__ == "__main__":
    main()
