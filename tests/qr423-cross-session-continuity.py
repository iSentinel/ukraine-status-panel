#!/usr/bin/env python3
"""Compare two real QR423 RGB sessions without claiming optical acceptance."""

import argparse
from datetime import datetime
from hashlib import sha256
import importlib.util
import json
import os
from types import ModuleType
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "tests/qr423-postpower-evidence.py"
MAX_SESSION_GAP_SECONDS = 10800
UPTIME_SAMPLING_TOLERANCE_SECONDS = 15


def read_validator() -> ModuleType:
    """Reuse the existing exact-version RGB per-session checks."""
    spec = importlib.util.spec_from_file_location("qr423source", VALIDATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_capture(path: Path) -> tuple[bytes, list[dict]]:
    """Use the same strict snapshot reader as the single-session analyzer."""
    return read_validator().parse_capture(path)


def endpoints(rows: list[dict]) -> tuple[dict, dict]:
    """Take original first and last samples after strict validation."""
    sample_rows = [row for row in rows if row.get("kind") == "sample"]
    if len(sample_rows) != 13:
        raise ValueError("Expected 13 original sample records")
    first, last = sample_rows[0], sample_rows[-1]
    return first, last


def parse_utc(value: str) -> datetime:
    """Parse aware timestamps, rejecting missing timezones."""
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Naive time in RGB capture")
    return stamp


def compare(old_rows: list[dict], new_rows: list[dict]) -> dict:
    """Require uptime/counters to agree with sampled wall-clock passage."""
    validator = read_validator()
    previous = validator.validate(old_rows)
    current = validator.validate(new_rows)
    old_first, old_last = endpoints(old_rows)
    new_first, new_last = endpoints(new_rows)
    old_end = old_last["values"]
    new_start = new_first["values"]
    wall = (parse_utc(new_first["utc"])
            - parse_utc(old_last["utc"])).total_seconds()
    uptime = new_start["Uptime"] - old_end["Uptime"]
    if not 0 < wall <= MAX_SESSION_GAP_SECONDS:
        raise ValueError("Cross-session wall-clock gap invalid")
    if uptime < 0 or abs(uptime - wall) > UPTIME_SAMPLING_TOLERANCE_SECONDS:
        raise ValueError("Uptime inconsistent with clock progression")
    return build_result(previous, current, old_end, new_start,
                        wall, uptime, new_last["utc"])


def build_result(previous: dict, current: dict, old_end: dict,
                 new_start: dict, wall: float, uptime: float,
                 latest_utc: str) -> dict:
    """Describe observational continuity without fabricated physical proof."""
    for name in ("RGB Late Frame Confirmations",
                 "RGB Hard Restart Attempts"):
        if old_end[name] != new_start[name]:
            raise ValueError("RGB counter changed between captures")
    return {
        "status": "PASS_SAMPLED_CONTINUITY_NOT_OPTICAL",
        "firmware": "0.115.423-dev",
        "first_session_samples": previous["samples"],
        "second_session_samples": current["samples"],
        "gap_seconds": round(wall, 3),
        "uptime_delta_seconds": round(uptime, 3),
        "uptime_wall_difference_seconds": round(uptime - wall, 3),
        "last_sample_utc": latest_utc,
        "rgb_late_inter_session_delta": 0,
        "rgb_hard_restart_inter_session_delta": 0,
        "api_actions_called": 0,
        "reset_indicated_by_sampled_uptime": False,
        "not_optical_or_touch_proof": True,
        "formal_release_approved": False,
    }


def arguments() -> argparse.Namespace:
    """Require two saved capture files and one exclusive output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--current", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new under an existing directory")
    return args


def main() -> None:
    """Hash, compare, and seal only the current analytical report."""
    args = arguments()
    raw_before, before = parse_capture(args.previous)
    raw_after, after = parse_capture(args.current)
    if sha256(raw_before).digest() == sha256(raw_after).digest():
        raise ValueError("Identical RGB capture reused")
    result = compare(before, after)
    result["previous_input_sha256"] = sha256(raw_before).hexdigest()
    result["current_input_sha256"] = sha256(raw_after).hexdigest()
    descriptor = os.open(args.output, os.O_WRONLY | os.O_EXCL | os.O_CREAT,
                         0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("QR423_CROSS_SESSION=PASS gap_s={} uptime_delta_s={}",
                result["gap_seconds"], result["uptime_delta_seconds"])


if __name__ == "__main__":
    main()
