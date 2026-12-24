#!/usr/bin/env python3
"""Validate saved RGB task-side sensor trends without visual claims."""

import argparse
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from typing import Any

from loguru import logger


MAX_BYTES = 1000000
ROOT = Path(__file__).resolve().parent
NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    """Reject duplicate JSON object keys instead of silently overriding."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def invalid_constant(value: str) -> None:
    """Reject non-standard NaN and Infinity numeric constants."""
    raise ValueError("Nonfinite JSON value: " + value)


def source_bytes(path: Path) -> bytes:
    """Read strict saved telemetry once via the common pinned file reader."""
    spec = spec_from_file_location(
        "usp_rgb_timeline_pinned_input", ROOT / "lcd-session-compare.py")
    reader = module_from_spec(spec)
    spec.loader.exec_module(reader)
    payload = reader.read_source(path, maximum=MAX_BYTES)
    reader.validate_jsonl(payload)
    return payload


def parse_bytes(payload: bytes) -> tuple:
    """Validate metadata, records and final footer from immutable bytes."""
    rows = [json.loads(line, object_pairs_hook=unique_pairs,
                       parse_constant=invalid_constant)
            for line in payload.splitlines()]
    if not 3 <= len(rows) <= 10002:
        raise ValueError("At least one sample and a footer required")
    meta, tail = rows[0], rows[-1]
    if (type(meta) is not dict or meta.get("kind") != "meta"
            or type(meta.get("schema")) is not int or meta["schema"] != 1
            or ("read_only" in meta and meta["read_only"] is not True)
            or meta.get("source") != "native_api_readonly"):
        raise ValueError("Missing versioned metadata")
    if (type(tail) is not dict or tail.get("kind") != "summary"
            or tail.get("status") != "CAPTURED_NOT_VISUAL_ACCEPTANCE"
            or tail.get("read_only") is not True
            or type(tail.get("samples")) is not int
            or tail["samples"] != len(rows) - 2):
        raise ValueError("Missing or inconsistent completion footer")
    return meta, rows[1:-1]


def read_rows(path: Path) -> tuple:
    """Preserve the original read API with strict pinned file semantics."""
    return parse_bytes(source_bytes(path))


def number(value: Any, maximum: int) -> int:
    """Require a finite, nonnegative integral metric, not a bool."""
    if (type(value) not in (int, float) or not 0 <= value <= maximum or int(value) != value):
        raise ValueError("Invalid nonnegative integral sensor value")
    return int(value)


def sample_values(row: dict) -> list[int]:
    """Require all three fresh task-side ESPHome diagnostic sensor values."""
    if type(row) is not dict or row.get("kind") != "sample":
        raise ValueError("Unexpected JSONL sample row")
    values, ages = row.get("values"), row.get("age_s")
    if type(values) is not dict or type(ages) is not dict:
        raise ValueError("Missing values or freshness")
    for name in NAMES:
        age = ages.get(name)
        if (type(age) not in (float, int) or not 0 <= age <= 30):
            raise ValueError("Missing or stale sensor " + name)
    return [number(values.get(name), 127 if name == NAMES[2]
                   else 4294967295) for name in NAMES]


def parse_timestamp(row: dict) -> datetime:
    """Accept only timezone-aware ISO 8601 sample timestamps."""
    raw = row.get("timestamp_utc")
    if type(raw) is not str or len(raw) > 48:
        raise ValueError("Missing UTC time")
    moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset().total_seconds() != 0:
        raise ValueError("Timestamp must be UTC")
    return moment


def sampled_page_event(index: int, stamp: datetime, previous: list[int],
                       current: list[int]) -> dict | None:
    """Record a sampled page change, not a physical frame completion."""
    if current[2] == previous[2]:
        return None
    late = current[0] - previous[0]
    restarts = current[1] - previous[1]
    return {
        "sample": index,
        "observed_at_utc": stamp.isoformat(),
        "from_page_index": previous[2],
        "to_page_index": current[2],
        "late_delta_since_previous_sample": late if late >= 0 else None,
        "restart_delta_since_previous_sample": restarts if restarts >= 0
        else None,
        "sampling_cannot_detect_intermediate_pages": True,
    }


def analyze(meta: dict, samples: list[dict]) -> dict:
    """Mark counter changes and discontinuities without visual inference."""
    if not samples:
        raise ValueError("At least one sample required")
    former, last_time, anomalies = None, None, []
    if len(samples) == 1:
        anomalies.append({"sample": 0, "kind": "INSUFFICIENT_SAMPLES"})
    counters, max_gap, page_events = [0, 0], 0.0, []
    for index, row in enumerate(samples):
        stamp = parse_timestamp(row)
        current = sample_values(row)
        if any(value >= 2**24 for value in current[:2]):
            anomalies.append({"sample": index, "kind": "FLOAT32_PRECISION_LIMIT"})
        if last_time is not None:
            gap = (stamp - last_time).total_seconds()
            if gap <= 0:
                raise ValueError("Nonmonotonic UTC timestamps")
            max_gap = max(max_gap, gap)
        if former is not None:
            if any(current[i] < former[i] for i in (0, 1)):
                anomalies.append({"sample": index, "kind": "COUNTER_DECREASE"})
            for i in (0, 1):
                if current[i] >= former[i]:
                    counters[i] += current[i] - former[i]
            event = sampled_page_event(index, stamp, former, current)
            if event is not None:
                page_events.append(event)
        last_time, former = stamp, current
    return timeline_report(meta, len(samples), counters, max_gap, anomalies,
                           page_events)


def timeline_report(meta: dict, count: int, counters: list[int],
                    max_gap: float, anomalies: list[dict],
                    page_events: list[dict]) -> dict:
    """Classify observations without making physical acceptance claims."""
    status = ("COUNTER_CONTINUITY_NO_GO" if anomalies else
              "COUNTER_CHANGES_REVIEW" if any(counters) else
              "COUNTERS_STABLE_NOT_VISUAL_ACCEPTANCE")
    page_status = ("OBSERVED_IN_SAMPLED_STATES" if page_events
                   else "NO_OBSERVED_PAGE_SWITCH")
    return {
        "status": status, "version_claimed": meta.get("version"),
        "sample_count": count, "max_sample_gap_s": max_gap,
        "late_confirmation_increments": counters[0],
        "hard_restart_attempt_increments": counters[1],
        "logical_page_changes": len(page_events), "anomalies": anomalies,
        "page_transition_coverage": page_status,
        "sampled_page_transition_events": page_events,
        "real_device_origin_authenticated": False,
        "physical_frame_completion_proven": False,
        "flicker_absence_proven": False, "can_accept_firmware": False,
        "human_timed_visual_marker_present": False,
    }


def inspect(path: Path) -> dict:
    """Bind RGB analysis and SHA256 to one checked byte snapshot."""
    payload = source_bytes(path)
    meta, samples = parse_bytes(payload)
    report = analyze(meta, samples)
    report["input_sha256"] = sha256(payload).hexdigest()
    return report


def main() -> int:
    """Create only a new offline machine-readable timeline report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new with an existing parent")
    try:
        report = inspect(args.input)
        raw = (json.dumps(report, ensure_ascii=False, indent=2,
                          allow_nan=False) + "\n").encode("utf-8")
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
    except (OSError, ValueError, RecursionError, OverflowError):
        logger.error("LCD_RGB_COUNTER_TIMELINE=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_RGB_COUNTER_TIMELINE={} samples={} page_changes={} "
                "visual_acceptance=False", report["status"],
                report["sample_count"], report["logical_page_changes"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
