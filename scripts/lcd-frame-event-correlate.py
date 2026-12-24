#!/usr/bin/env python3
"""Correlate offline LCD frame events, never certify hardware or release."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
import stat
from pathlib import Path

from loguru import logger


MAX_BYTES = 1 << 20
MAX_EVENTS = 10000
EVENT_TYPES = {"submit", "hw_complete", "lvgl_ready", "rgb_restart"}


def unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous duplicate JSON keys in supplied evidence."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON evidence key")
        result[key] = value
    return result


def invalid_constant(value: str) -> None:
    """Reject JSON NaN and Infinity values."""
    raise ValueError("Non-finite JSON value")


def finite_float(value: str) -> float:
    """Reject overflow to infinity even in otherwise unused fields."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite JSON value")
    return number


def check_depth(line: str) -> None:
    """Bound JSON nesting independently of interpreter recursion limits."""
    depth, quoted, escaped = 0, False, False
    for char in line:
        if quoted:
            if escaped:
                escaped = False
            elif char == chr(92):
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > 64:
                raise ValueError("Excessive JSON nesting")
        elif char in "]}":
            depth -= 1
            if depth < 0:
                raise ValueError("Malformed JSON nesting")


def read_record(line: str) -> dict:
    """Decode one strict JSON object."""
    check_depth(line)
    try:
        record = json.loads(line, parse_constant=invalid_constant,
                            parse_float=finite_float, object_pairs_hook=unique_pairs)
    except RecursionError as exc:
        raise ValueError("Excessive JSON nesting") from exc
    if type(record) is not dict:
        raise ValueError("Expected JSON object")
    return record


def bounded_file(path: Path) -> str:
    """Read a bounded regular file and reject detected concurrent mutation."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Evidence must be a readable local file") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("Unsafe, empty or oversized evidence")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or len(raw) > MAX_BYTES
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Evidence changed during inspection")
    finally:
        os.close(fd)
    return raw.decode("utf-8")


def validate_footer(footer: dict, count: int) -> None:
    """Reject truncated captures and untrusted completion claims."""
    if (type(footer) is not dict or footer.get("kind") != "summary"
            or footer.get("status") != "CAPTURED_NOT_VISUAL_ACCEPTANCE"
            or footer.get("read_only") is not True
            or type(footer.get("events")) is not int
            or footer["events"] != count):
        raise ValueError("Missing or mismatched terminal capture summary")
    dropped = footer.get("dropped_events")
    complete = footer.get("capture_complete")
    if (type(dropped) is not int or not 0 <= dropped <= 4294967295
            or type(complete) is not bool
            or complete is not (dropped == 0)):
        raise ValueError("Invalid lost-event count or capture completeness")


def validate_meta(meta: dict, synthetic: bool = False) -> None:
    """Require versioned capture metadata and an explicit allowed source."""
    allowed = ("device_readonly", "synthetic_host_freertos_queue") if synthetic else ("device_readonly",)
    if (type(meta) is not dict or meta.get("kind") != "meta"
            or type(meta.get("schema")) is not int or meta["schema"] != 1
            or meta.get("source") not in allowed or meta.get("read_only") is not True):
        raise ValueError("Missing expected read-only trace metadata")


def validate_event(record: dict) -> None:
    """Validate both parsed and direct event records before correlation."""
    if type(record) is not dict or record.get("kind") != "event":
        raise ValueError("Only event records allowed before summary")
    frame = record.get("frame_id")
    if type(frame) is not int or not 0 < frame <= MAX_EVENTS:
        raise ValueError("Invalid frame identifier")
    if type(record.get("event")) is not str or record["event"] not in EVENT_TYPES:
        raise ValueError("Unexpected frame event type")


def read_events(path: Path) -> tuple[dict, list[dict], dict]:
    """Require metadata, strictly bounded events and a terminal footer."""
    lines = bounded_file(path).splitlines()
    if not 3 <= len(lines) <= MAX_EVENTS + 2:
        raise ValueError("Wrong LCD trace record count")
    records = [read_record(line) for line in lines]
    meta, events, footer = records[0], records[1:-1], records[-1]
    validate_meta(meta)
    validate_footer(footer, len(events))
    for record in events:
        validate_event(record)
    return meta, events, footer


def utc_time(value: object) -> datetime:
    """Parse explicit offset-aware timestamps into UTC."""
    if type(value) is not str or len(value) > 48:
        raise ValueError("Invalid event timestamp")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Event timestamp must include timezone")
    return stamp.astimezone(timezone.utc)


def aligned_timeline(events: list[dict]) -> list[datetime]:
    """Require chronological time within one read-only capture."""
    stamps = [utc_time(row.get("timestamp_utc")) for row in events]
    if any(after < before for before, after in zip(stamps, stamps[1:])):
        raise ValueError("Event trace timestamps moved backwards")
    return stamps


def frame_transition(record: dict, states: dict[int, dict],
                     counts: dict[str, int]) -> None:
    """Distinguish hardware confirmation from LVGL release."""
    frame = record["frame_id"]
    event = record["event"]
    stage = states.get(frame)
    if event == "submit":
        counts["submitted"] += 1
        if len(states) > counts["lvgl_ready"]:
            counts["overlapping_submits"] += 1
        if stage is not None:
            counts["duplicate_submit"] += 1
        else:
            states[frame] = {"completed": False, "ready": False}
        return
    if stage is None:
        counts["orphan_events"] += 1
        return
    if event == "hw_complete":
        if stage["completed"] or stage["ready"]:
            counts["duplicate_or_late_complete"] += 1
        else:
            stage["completed"] = True
            counts["hardware_confirmed"] += 1
    elif event == "rgb_restart":
        if stage["ready"]:
            counts["restart_after_ready"] += 1
        else:
            counts["restarts"] += 1
    elif stage["ready"]:
        counts["duplicate_ready"] += 1
    else:
        stage["ready"] = True
        counts["lvgl_ready"] += 1
        if not stage["completed"]:
            counts["unconfirmed_ready"] += 1


def count_events(events: list[dict]) -> dict[str, int]:
    """Summarize frame transitions without assuming actual display delivery."""
    counts = {key: 0 for key in (
        "submitted", "hardware_confirmed", "lvgl_ready",
        "unconfirmed_ready", "duplicate_submit", "orphan_events",
        "duplicate_or_late_complete", "duplicate_ready", "restarts",
        "overlapping_submits", "restart_after_ready")}
    frames = {}
    for event in events:
        frame_transition(event, frames, counts)
    counts["pending_without_ready"] = sum(
        not frame["ready"] for frame in frames.values())
    counts["confirmed_without_ready"] = sum(
        frame["completed"] and not frame["ready"] for frame in frames.values())
    return counts


def marker_window(marker: dict | None, events: list[dict],
                  stamps: list[datetime], seconds: int) -> dict:
    """Correlate supplied visual marker without claiming causal certainty."""
    if marker is None:
        return {"status": "NO_HUMAN_MARKER", "nearby_events": []}
    if (type(marker) is not dict or marker.get("kind") != "human_visual_flicker_marker"
            or marker.get("source") != "human_manual"
            or marker.get("flicker_observed") is not True):
        raise ValueError("Marker is not a human visual flicker report")
    time = utc_time(marker.get("timestamp_utc"))
    close = [dict(event=event["event"], frame_id=event["frame_id"])
             for event, stamp in zip(events, stamps)
             if abs((stamp - time).total_seconds()) <= seconds]
    return {"status": "CORRELATED_TIME_WINDOW" if close else "NO_NEARBY_EVENTS",
            "nearby_events": close[:100], "nearby_total": len(close)}


def validate_analysis(meta: dict, events: list[dict], footer: dict | None) -> None:
    """Enforce the same inventory contract on in-memory input."""
    validate_meta(meta, synthetic=True)
    if type(events) is not list or not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError("Invalid analysis event count")
    for record in events:
        validate_event(record)
    if footer is not None:
        validate_footer(footer, len(events))


def analyze(meta: dict, events: list[dict], marker: dict | None = None,
            window: int = 30, footer: dict | None = None) -> dict:
    """Report dropped events, but never promote a trace to acceptance."""
    if type(window) is not int or not 1 <= window <= 900:
        raise ValueError("Correlation window must be 1..900 seconds")
    validate_analysis(meta, events, footer)
    stamps = aligned_timeline(events)
    counts = count_events(events)
    anomalies = [key for key in (
        "unconfirmed_ready", "duplicate_submit", "orphan_events",
        "duplicate_or_late_complete", "duplicate_ready",
        "pending_without_ready", "overlapping_submits",
        "restart_after_ready") if counts[key]]
    dropped = footer["dropped_events"] if footer is not None else None
    if dropped:
        anomalies.append("capture_event_loss")
    status = ("INCOMPLETE_CAPTURE" if dropped else
              "ANOMALIES_REVIEW" if anomalies else "HOST_ANALYSIS_ONLY")
    return {
        "status": status,
        "trace_source_claimed": meta.get("source"),
        "event_count": len(events), "counts": counts,
        "dropped_events": dropped,
        "capture_integrity": ("DECLARED_LOSS" if dropped else
                              "DECLARED_NO_LOSS_UNVERIFIED" if footer else
                              "UNKNOWN_SYNTHETIC_INPUT"),
        "anomalies": anomalies,
        "human_event": marker_window(marker, events, stamps, window),
        "actual_device_trace_authenticated": False,
        "physical_flicker_fixed": False, "may_accept_firmware": False,
    }


def save_report(path: Path, report: dict) -> None:
    """Write private evidence exclusively and synchronize its contents."""
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as sink:
        json.dump(report, sink, indent=2, ensure_ascii=False, allow_nan=False)
        sink.write("\n")
        sink.flush()
        os.fsync(sink.fileno())


def main() -> int:
    """Read two local files and optionally create a new JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--human-marker", type=Path)
    parser.add_argument("--window-seconds", type=int, default=30)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 1 <= args.window_seconds <= 900:
        parser.error("Correlation window must be 1..900 seconds")
    try:
        meta, events, footer = read_events(args.trace)
        marker = read_record(bounded_file(args.human_marker)) if args.human_marker else None
        report = analyze(meta, events, marker, args.window_seconds, footer)
        if args.output:
            save_report(args.output, report)
    except (OSError, ValueError, OverflowError, RecursionError):
        logger.error("LCD_FRAME_EVENT_CORRELATE=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_FRAME_EVENT_CORRELATE={} events={} anomalies={} "
                "physical_acceptance=False", report["status"],
                report["event_count"], report["anomalies"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
