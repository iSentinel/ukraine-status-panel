#!/usr/bin/env python3
"""Analyze read-only LCD telemetry without claiming visual acceptance."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
import stat
from pathlib import Path
from typing import Any

from loguru import logger


def parse_args():
    """Accept an existing trace and an optional human event timestamp."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    event_group = parser.add_mutually_exclusive_group()
    event_group.add_argument("--event-utc", help="ISO 8601 event time")
    event_group.add_argument("--event-file", type=Path,
                             help="JSON human marker from event-marker tool")
    parser.add_argument("--window", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.window <= 900:
        parser.error("--window must be 1..900 seconds")
    if not args.input.is_file() or args.output.exists():
        parser.error("input must exist and output must be a new file")
    if not args.output.parent.is_dir():
        parser.error("output parent directory must exist")
    return args


def utc_datetime(value: str) -> datetime:
    """Reject ambiguous local timestamps without a timezone offset."""
    if type(value) is not str or len(value) > 48:
        raise ValueError("Invalid timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Time must include UTC offset")
    return result.astimezone(timezone.utc)


def validate_sample(row: dict) -> None:
    """Reject forged or non-finite sample values and cache ages."""
    values = row.get("values")
    ages = row.get("age_s", {})
    if not isinstance(values, dict) or not values:
        raise ValueError("Missing telemetry values")
    if not isinstance(ages, dict) or not set(ages).issubset(values):
        raise ValueError("Metric age keys must match reported values")
    for field in (values, ages):
        if any(not isinstance(name, str) or not name
               for name in field):
            raise ValueError("Metric names must be nonempty strings")
        if any(type(number) not in (int, float)
               or not -1e100 <= number <= 1e100 for number in field.values()):
            raise ValueError("Non-finite or invalid metric number")
    if any(age < 0 for age in ages.values()):
        raise ValueError("Metric cache ages must be nonnegative")


def validate_rows(rows: list) -> None:
    """Enforce one meta, samples and at most one final terminal row."""
    if not rows or not isinstance(rows[0], dict) or (
            rows[0].get("kind") != "meta"):
        raise ValueError("Missing capture metadata")
    if rows[0].get("read_only") is not True:
        raise ValueError("Capture must declare read-only mode")
    terminal = {"summary", "interruption"}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("Telemetry record must be a JSON object")
        kind = row.get("kind")
        if index == 0:
            continue
        if kind == "sample":
            validate_sample(row)
        elif type(kind) is not str or kind not in terminal or index != len(rows) - 1:
            raise ValueError("Unexpected or misplaced telemetry record")
    if len(rows) < 2:
        raise ValueError("Missing telemetry samples")


TRACE_LIMIT = 20 * 1024 * 1024
MARKER_LIMIT = 1024 * 1024


def bounded_bytes(path: Path, limit: int) -> bytes:
    """Read one bounded regular-file snapshot and detect metadata changes."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Evidence must be a readable regular file") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("Unsafe, empty or oversized evidence")
        stream = os.fdopen(fd, "rb")
    except (OSError, ValueError):
        os.close(fd)
        raise
    with stream:
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > limit
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Evidence changed during inspection")
    return raw


def unique_fields(pairs: list[tuple[str, Any]]) -> dict:
    """Refuse duplicate keys before interpreting trace metadata."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evidence key")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    """Reject nonstandard JSON numeric constants."""
    raise ValueError("Non-finite evidence number")


def finite_float(value: str) -> float:
    """Reject exponent overflow before accepting JSON numeric values."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite evidence number")
    return number


def parse_trace(raw: bytes) -> tuple:
    """Validate the first metadata row and chronological sample records."""
    rows = [json.loads(line, object_pairs_hook=unique_fields,
                       parse_constant=reject_constant, parse_float=finite_float)
            for line in raw.decode("utf-8").splitlines()]
    validate_rows(rows)
    samples = [row for row in rows if row.get("kind") == "sample"]
    if not samples:
        raise ValueError("No telemetry samples")
    times = [utc_datetime(row.get("timestamp_utc")) for row in samples]
    if any(right <= left for left, right in zip(times, times[1:])):
        raise ValueError("Samples must be strictly chronological")
    footer = rows[-1] if rows[-1].get("kind") == "summary" else None
    if footer is not None and (type(footer.get("samples")) is not int
                               or footer["samples"] != len(samples)):
        raise ValueError("Final sample count differs from trace")
    if footer is not None and footer.get("status") not in (
        None, "CAPTURED_NOT_FLICKER_ACCEPTANCE"
    ):
        raise ValueError("Unrecognized capture completion status")
    interruptions = [row for row in rows if row.get("kind") == "interruption"]
    if footer is not None and interruptions:
        raise ValueError("Capture cannot complete after an interruption")
    interrupted = interruptions[-1] if interruptions else None
    if interrupted and (type(interrupted.get("samples_saved", len(samples))) is not int
                        or interrupted.get("samples_saved", len(samples)) != len(samples)):
        raise ValueError("Interrupted sample count differs from trace")
    return rows[0], samples, times, footer is not None, interrupted


def read_trace_snapshot(path: Path) -> tuple[tuple, str]:
    """Bind parsed telemetry to the exact same bytes used for its digest."""
    raw = bounded_bytes(path, TRACE_LIMIT)
    return parse_trace(raw), sha256(raw).hexdigest()


def read_trace(path: Path) -> tuple:
    """Keep the existing parser interface for offline callers."""
    return read_trace_snapshot(path)[0]


def describe_metrics(samples):
    """Summarize numeric ranges, deltas and maximum cached-value ages."""
    names = sorted({name for sample in samples
                    for name in sample.get("values", {})})
    result = {}
    for name in names:
        values = [row["values"][name] for row in samples
                  if name in row.get("values", {})]
        ages = [row.get("age_s", {})[name] for row in samples
                if name in row.get("age_s", {})]
        result[name] = {
            "min": min(values), "max": max(values),
            "first": values[0], "last": values[-1],
            "last_minus_first": values[-1] - values[0],
            "max_age_seconds": max(ages) if ages else None,
        }
    return result


QA_REFRESH_FIELDS = (
    "QA LCD Handlers", "QA LCD Render Attempts",
    "QA LCD Render Completed", "QA LCD Render Missing Ready",
    "QA LCD Slow Handlers", "QA LCD Max Handler Duration",
)


def qa_counter_issues(samples, name):
    """Flag gaps, resets, stale values and float32 precision limits."""
    values = [row.get("values", {}).get(name) for row in samples]
    actual = [value for value in values if value is not None]
    ages = [row.get("age_s", {}).get(name) for row in samples]
    problems = []
    if len(actual) < 2:
        problems.append("INSUFFICIENT_SAMPLES")
    if len(actual) != len(values):
        problems.append("PARTIAL_COVERAGE")
    if any(right < left for left, right in zip(actual, actual[1:])):
        problems.append("COUNTER_DECREASE_OR_RESET")
    if any(value >= 16777216 for value in actual):
        problems.append("FLOAT32_PRECISION_LIMIT")
    if any(age is None for age in ages):
        problems.append("CACHE_AGE_UNKNOWN")
    elif any(age > 30 for age in ages):
        problems.append("STALE_CACHE_VALUE")
    return problems


def qa_refresh_diagnostics(metrics, samples=None, uptime_resets=0):
    """Suppress misleading counter deltas when samples are unreliable."""
    observed = {name: metrics[name] for name in QA_REFRESH_FIELDS
                if name in metrics}
    counter_names = [name for name in observed
                     if name != "QA LCD Max Handler Duration"]
    issues = {}
    if samples is not None:
        for name in counter_names:
            found = qa_counter_issues(samples, name)
            if uptime_resets:
                found.append("DEVICE_UPTIME_RESET")
            if found:
                issues[name] = found
    deltas = {name: observed[name]["last_minus_first"]
              for name in counter_names if name not in issues}
    maximum = observed.get("QA LCD Max Handler Duration", {}).get("max")
    return {
        "available": bool(observed),
        "complete": len(observed) == len(QA_REFRESH_FIELDS),
        "observed_metrics": sorted(observed),
        "sampled_delta": deltas,
        "max_handler_ms": maximum,
        "counter_quality_issues": issues,
        "deltas_checked_against_samples": samples is not None,
        "not_visual_flicker_evidence": True,
    }


def stale_metric_counts(samples, threshold=30):
    """Count snapshots with old values, without labeling hardware faulty."""
    counts = {}
    for sample in samples:
        for name, age in sample.get("age_s", {}).items():
            if age > threshold:
                counts[name] = counts.get(name, 0) + 1
    return counts


def event_window(samples, times, event, window):
    """Select nearby measurements but never infer LCD behavior."""
    matches = []
    for row, timestamp in zip(samples, times):
        offset = (timestamp - event).total_seconds()
        if abs(offset) <= window:
            matches.append({"offset_seconds": round(offset, 2),
                            "timestamp_utc": row["timestamp_utc"],
                            "values": row["values"],
                            "age_s": row.get("age_s", {})})
    return matches


def event_classification(event, times, nearby):
    """Separate missing coverage from events outside the recording."""
    if event < times[0] or event > times[-1]:
        return "EVENT_OUTSIDE_CAPTURE"
    if not nearby:
        return "EVENT_UNSAMPLED_GAP"
    return "HUMAN_EVENT_CORRELATION"


def requested_event(args: Any) -> str | None:
    """Return a verified manual timestamp or an explicit CLI event time."""
    event_file = getattr(args, "event_file", None)
    if event_file is None:
        return args.event_utc
    marker = json.loads(bounded_bytes(event_file, MARKER_LIMIT),
                        object_pairs_hook=unique_fields,
                        parse_constant=reject_constant, parse_float=finite_float)
    if type(marker) is not dict:
        raise ValueError("Expected marker object")
    if (marker.get("kind") != "human_visual_flicker_marker"
            or marker.get("source") != "human_manual"
            or marker.get("flicker_observed") is not True):
        raise ValueError("Expected explicit human visual flicker marker")
    timestamp = marker.get("timestamp_utc")
    utc_datetime(timestamp)
    return timestamp


def analyze(args):
    """Produce a limited report suitable for later human correlation."""
    meta, samples, times, completed, interrupted = read_trace(args.input)
    gaps = [(right - left).total_seconds()
            for left, right in zip(times, times[1:])]
    uptimes = [row["values"]["Uptime"] for row in samples
               if "Uptime" in row.get("values", {})]
    resets = sum(b < a for a, b in zip(uptimes, uptimes[1:]))
    metrics = describe_metrics(samples)
    report = {
        "status": ("BASELINE_ONLY" if completed else
                   "INTERRUPTED_CAPTURE" if interrupted else
                   "INCOMPLETE_CAPTURE"),
        "interruption_reason": (interrupted or {}).get("reason"),
        "version": meta.get("version"),
        "capture_completed": completed,
        "sample_count": len(samples),
        "elapsed_seconds": round((times[-1] - times[0]).total_seconds(), 2),
        "max_sample_gap_seconds": max(gaps, default=0),
        "uptime_decreases": resets,
        "metrics": metrics,
        "qa_refresh_diagnostics": qa_refresh_diagnostics(
            metrics, samples, resets),
        "stale_age_threshold_seconds": 30,
        "stale_metric_sample_counts": stale_metric_counts(samples),
        "flicker_detected_by_software": False,
        "flicker_excluded_by_software": False,
    }
    event_text = requested_event(args)
    if event_text:
        event = utc_datetime(event_text)
        matched = event_window(samples, times, event, args.window)
        status = event_classification(event, times, matched)
        report.update(event_status=status,
                      event_utc=event.isoformat(),
                      nearby_samples=matched,
                      window_seconds=args.window)
        if completed:
            report["status"] = status
    return report


def publish_report(path: Path, report: dict) -> None:
    """Write a private exclusive report and synchronize the file."""
    payload = (json.dumps(report, ensure_ascii=False, indent=2,
                          allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    """Write a non-overwriting report and concise result."""
    args = parse_args()
    try:
        report = analyze(args)
        publish_report(args.output, report)
    except (OSError, ValueError, RecursionError):
        logger.error("LCD_TRACE_ANALYSIS=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_TRACE_ANALYSIS={} samples={}",
                report["status"], report["sample_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
