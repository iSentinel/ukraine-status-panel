#!/usr/bin/env python3
"""Compare consecutive saved LCD diagnostic sessions without visual claims."""

import argparse
import math
import os
import stat
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from types import ModuleType
from typing import Any

from loguru import logger


ROOT = Path(__file__).resolve().parent
METRICS = ("Uptime", "Free Heap", "Free PSRAM", "Wi-Fi RSSI",
           "Panel Loop Stack Headroom", "Alert Accepted Frames",
           "Alert Rejected Frames", "Alert Data Age")
MAX_TRACE_BYTES = 524288
MAX_JSON_NESTING = 64


def module_from_file(name: str, filename: str) -> ModuleType:
    """Load existing shared trace validators from this test directory."""
    spec = spec_from_file_location(name, ROOT / filename)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def open_source(path: Path) -> int:
    """Open a saved trace without following linked parent directories."""
    path = path.absolute()
    if ".." in path.parts or len(path.parts) < 2:
        raise ValueError("Unsafe capture path")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY |
                            os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        return os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW |
                       os.O_NONBLOCK, dir_fd=directory)
    except OSError as exc:
        raise ValueError("Missing or linked saved capture") from exc
    finally:
        os.close(directory)


def read_source(path: Path, maximum: int = MAX_TRACE_BYTES) -> bytes:
    """Read exact bounded regular-file bytes through one pinned handle."""
    if type(maximum) is not int or not 16 <= maximum <= 1000000:
        raise ValueError("Unsupported saved capture size limit")
    fd = open_source(path)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Capture input must be a regular file")
        if not 16 <= before.st_size <= maximum:
            raise ValueError("Capture outside permitted size")
        chunks, size = [], 0
        while size <= maximum:
            chunk = os.read(fd, maximum + 1 - size)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(fd)
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if (len(payload) != before.st_size
                or any(getattr(before, key) != getattr(after, key)
                       for key in fields)):
            raise ValueError("Saved capture changed while reading")
        return payload
    finally:
        os.close(fd)


def unique_object(pairs: list[tuple[str, Any]]) -> dict:
    """Reject ambiguous duplicate JSON keys at every nesting depth."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def strict_float(value: str) -> float:
    """Reject non-finite numeric exponent results in ignored fields."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite JSON float")
    return number


def reject_constant(value: str) -> None:
    """Refuse NaN and Infinity even outside required telemetry."""
    raise ValueError("Nonstandard JSON numeric constant")


def check_json_depth(line: bytes) -> None:
    """Bound quote-aware JSON nesting before the strict parser runs."""
    depth, quoted, escaped = 0, False, False
    for byte in line:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte in (91, 123):
            depth += 1
            if depth > MAX_JSON_NESTING:
                raise ValueError("JSON nesting exceeds safe limit")
        elif byte in (93, 125):
            depth -= 1
            if depth < 0:
                raise ValueError("Malformed JSON nesting")


def validate_jsonl(payload: bytes) -> None:
    """Reject malformed, ambiguous or nonfinite JSON before snapshot QA."""
    try:
        for line in payload.splitlines():
            check_json_depth(line)
            json.loads(line, object_pairs_hook=unique_object,
                       parse_constant=reject_constant,
                       parse_float=strict_float)
    except (UnicodeDecodeError, json.JSONDecodeError,
            RecursionError) as exc:
        raise ValueError("Invalid saved JSONL") from exc


def validate_file(path: Path) -> None:
    """Bound local trace size and refuse a linked input file."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing trace or linked input")
    if not 16 <= path.stat().st_size <= MAX_TRACE_BYTES:
        raise ValueError("Trace size outside allowed bounds")


def verify_capture(payload: bytes, version: str, reader: ModuleType,
                   comparator: ModuleType) -> tuple:
    """Check one completed recent-format trace and all core metrics."""
    meta, samples, times, completed, interrupted = reader.parse_trace(payload)
    if meta.get("version") != version:
        raise ValueError("Expected the same explicit physical version")
    if not completed or interrupted or len(samples) < 3:
        raise ValueError("Incomplete, interrupted or short capture")
    for name in METRICS:
        comparator.measurements(samples, name)
    uptimes = comparator.measurements(samples, "Uptime")
    if any(b < a for a, b in zip(uptimes, uptimes[1:])):
        raise ValueError("Uptime decreased inside a capture")
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    if any(gap > 60 for gap in gaps):
        raise ValueError("Capture contains an unsampled long gap")
    return samples, times, max(gaps, default=0)


def continuity(first: list, second: list, first_times: list,
               second_times: list, comparator: ModuleType) -> float:
    """Refuse reordered or reset captures, allowing numeric clock jitter."""
    separation = (second_times[0] - first_times[-1]).total_seconds()
    if separation <= 0:
        raise ValueError("Capture intervals overlap or are out of order")
    old = comparator.measurements(first, "Uptime")[-1]
    new = comparator.measurements(second, "Uptime")[0]
    if new < old:
        raise ValueError("Device uptime reset between captures")
    if abs((new - old) - separation) > 30:
        raise ValueError("Uptime continuity disagrees with capture clock")
    return round(separation, 3)


def compare_metrics(first: list, second: list, comparator: ModuleType) -> dict:
    """Summarize matching recorded metrics without inferring device state."""
    return {
        name: {
            "first": comparator.metric_profile(first, name),
            "second": comparator.metric_profile(second, name),
        }
        for name in METRICS
    }


def analyze(first_path: Path, second_path: Path, expected_version: str) -> dict:
    """Compare strict snapshots rather than mutable original paths."""
    reader = module_from_file("trace", "lcd-flicker-trace-analyze.py")
    comparator = module_from_file("usp_old_comparator",
                                  "lcd-flicker-baseline-compare.py")
    originals = [read_source(first_path), read_source(second_path)]
    for payload in originals:
        validate_jsonl(payload)
    first, first_times, first_gap = verify_capture(
        originals[0], expected_version, reader, comparator)
    second, second_times, second_gap = verify_capture(
        originals[1], expected_version, reader, comparator)
    separation = continuity(first, second, first_times, second_times,
                            comparator)
    metrics = compare_metrics(first, second, comparator)
    return {
        "status": "COMPARABLE_SAVED_TRACES_ONLY",
        "expected_version": expected_version,
        "first_samples": len(first), "second_samples": len(second),
        "first_duration_s": round(
            (first_times[-1] - first_times[0]).total_seconds(), 3),
        "second_duration_s": round(
            (second_times[-1] - second_times[0]).total_seconds(), 3),
        "first_max_gap_s": round(first_gap, 3),
        "second_max_gap_s": round(second_gap, 3),
        "between_captures_gap_s": separation,
        "uptime_continuity_consistent": True,
        "metrics": metrics,
        "sha256": {key: sha256(payload).hexdigest()
                   for key, payload in zip(("first", "second"), originals)},
        "device_identity_cryptographically_proven": False,
        "device_contacted": False, "device_settings_modified": False,
        "visual_flicker_excluded": False, "memory_leak_excluded": False,
        "physical_lcd_acceptance": False,
    }


def parse_args() -> argparse.Namespace:
    """Require immutable inputs and a new, independent output file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--second", type=Path, required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = (args.first, args.second)
    if not args.expected_version.startswith("0.115."):
        parser.error("Explicit expected panel version required")
    if (any(not path.is_file() for path in paths)
            or args.first.resolve() == args.second.resolve()
            or not args.output.parent.is_dir()
            or args.output.exists()
            or args.output.resolve() in {p.resolve() for p in paths}):
        parser.error("Need distinct existing traces and a new output")
    return args


def main() -> int:
    """Write one report with no network or device interaction."""
    args = parse_args()
    try:
        result = analyze(args.first, args.second, args.expected_version)
        reader = module_from_file("trace_report", "lcd-flicker-trace-analyze.py")
        reader.publish_report(args.output, result)
    except (OSError, ValueError, RecursionError):
        logger.error("LCD_SESSION_COMPARISON=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_SESSION_COMPARISON=PASS saved_only={} samples={}/{}",
                result["expected_version"], result["first_samples"],
                result["second_samples"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
