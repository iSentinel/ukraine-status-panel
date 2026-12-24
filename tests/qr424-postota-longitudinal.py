#!/usr/bin/env python3
"""Verify QR424 uptime and RGB counters across two saved read-only sessions."""

import argparse
from datetime import datetime
from hashlib import sha256
import importlib.util
import json
import math
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "tests/qr423-postpower-evidence.py"
VERSION = "0.115.424-dev"
SENSOR_COUNTERS = ("RGB Late Frame Confirmations",
                   "RGB Hard Restart Attempts")


def oracle():
    """Load the existing strict sensor validator for the installed version."""
    spec = importlib.util.spec_from_file_location("qr424_oracle", ORACLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.VERSION == "0.115.423-dev"
    module.VERSION = VERSION
    return module


def capture(path):
    """Reject unsafe input and require one complete bounded JSONL capture."""
    if (not path.is_file() or path.is_symlink()
            or not 0 < path.stat().st_size < 2_000_000):
        raise ValueError("Missing, empty, linked or oversized RGB capture")
    contents = path.read_bytes()
    rows = [json.loads(line) for line in contents.splitlines()]
    if len(rows) < 14:
        raise ValueError("Too few RGB rows for a complete capture")
    return contents, rows


def sample_bounds(rows):
    """Use timestamps and uptime from the actual first/last sampled rows."""
    samples = [row for row in rows if row.get("kind") == "sample"]
    if len(samples) < 12:
        raise ValueError("Too few RGB samples")
    return samples[0], samples[-1]


def time_value(raw):
    """Accept only offset-aware timestamps and finite time deltas."""
    timestamp = datetime.fromisoformat(raw)
    if timestamp.utcoffset() is None:
        raise ValueError("Offset-aware timestamps required")
    return timestamp


def compare(first, second):
    """Validate both sessions, and reject cross-session reset or RGB faults."""
    check = oracle()
    older, newer = check.validate(first), check.validate(second)
    assert older["firmware"] == newer["firmware"] == VERSION
    _, last = sample_bounds(first)
    initial, _ = sample_bounds(second)
    before, after = last["values"], initial["values"]
    wall = (time_value(initial["utc"]) - time_value(last["utc"])).total_seconds()
    uptime = after["Uptime"] - before["Uptime"]
    if (not math.isfinite(wall) or not math.isfinite(uptime)
            or not 0 < wall <= 14400 or uptime < 0
            or abs(wall - uptime) > 15):
        raise ValueError("Cross-session uptime does not match elapsed time")
    if any(before[name] != after[name] for name in SENSOR_COUNTERS):
        raise ValueError("RGB counters changed between observations")
    return older, newer, wall, uptime


def analyze(first_raw, first, second_raw, second):
    """Provide hashes and continuity while explicitly excluding optical proof."""
    if sha256(first_raw).digest() == sha256(second_raw).digest():
        raise ValueError("Same capture cannot be compared with itself")
    older, newer, wall, uptime = compare(first, second)
    return {
        "status": "PASS_SAMPLED_QR424_CONTINUITY_NOT_OPTICAL",
        "firmware": VERSION,
        "previous_samples": older["samples"],
        "current_samples": newer["samples"],
        "gap_seconds": round(wall, 3),
        "uptime_delta_seconds": round(uptime, 3),
        "uptime_wall_difference_seconds": round(uptime - wall, 3),
        "rgb_late_between_sessions": 0,
        "rgb_hard_restart_between_sessions": 0,
        "api_actions_called": 0,
        "optical_or_touch_acceptance": False,
        "reboot_indicated_by_sampled_uptime": False,
        "formal_release_approved": False,
        "previous_sha256": sha256(first_raw).hexdigest(),
        "current_sha256": sha256(second_raw).hexdigest(),
        "strict_oracle_sha256": sha256(ORACLE.read_bytes()).hexdigest(),
    }


def options():
    """Require two saved captures and an unused private report destination."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--current", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if (args.output.exists() or args.output.is_symlink()
            or not args.output.parent.is_dir()):
        parser.error("Output must be a new file in an existing directory")
    return args


def main():
    """Store one fail-closed report without accessing the physical panel."""
    args = options()
    first_raw, first = capture(args.previous)
    second_raw, second = capture(args.current)
    result = analyze(first_raw, first, second_raw, second)
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR424_POSTOTA_LONGITUDINAL=PASS gap={} uptime={} "
                "optical=False", result["gap_seconds"],
                result["uptime_delta_seconds"])


if __name__ == "__main__":
    main()
