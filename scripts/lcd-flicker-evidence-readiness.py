#!/usr/bin/env python3
"""Check LCD flicker evidence without approving or contacting the panel."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
import re
import stat
from pathlib import Path
from typing import Any, BinaryIO

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts/0.115.420-dev-r8-shelly-connection-20261106"
JSON_LIMIT = 1 << 20
RAW_LIMIT = 64 << 20
DEFAULTS = {
    "baseline": ART / "lcd-offline-baseline-checkpoint-20261107-1148.json",
    "analysis": ART / "lcd-flicker-offline-baseline-analysis-20261106-2224.json",
    "uart": ART / "lcd-uart-analysis-412-baseline-20261106.json",
}


def reject_nonfinite(value: str) -> None:
    """Refuse non-standard JSON numeric constants before validation."""
    raise ValueError("Non-finite JSON number: " + value)


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject repeated keys so one field cannot mask another."""
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f"Duplicate evidence field: {key}")
        record[key] = value
    return record


def check_snapshot(before: os.stat_result, after: os.stat_result,
                   count: int, limit: int) -> None:
    """Reject size changes and detected mutation during a bounded read."""
    if (count != before.st_size or count > limit
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns):
        raise ValueError("Evidence changed during inspection")


def open_evidence(path: Path, limit: int) -> tuple[BinaryIO, os.stat_result]:
    """Open a regular nonempty file without following its final symlink."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError("Evidence must be a readable local file") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError("Unsafe, empty or oversized evidence")
        return os.fdopen(fd, "rb"), before
    except (OSError, ValueError):
        os.close(fd)
        raise


def finite_float(value: str) -> float:
    """Reject exponent overflow as well as nonstandard numeric constants."""
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite JSON number")
    return result


def safe_object(path: Path) -> dict[str, Any]:
    """Read one bounded stable JSON snapshot from a regular descriptor."""
    stream, before = open_evidence(path, JSON_LIMIT)
    with stream:
        raw = stream.read(JSON_LIMIT + 1)
        check_snapshot(before, os.fstat(stream.fileno()), len(raw), JSON_LIMIT)
    result = json.loads(raw.decode("utf-8"), parse_constant=reject_nonfinite,
                        parse_float=finite_float, object_pairs_hook=unique_fields)
    if type(result) is not dict:
        raise ValueError("Expected evidence object")
    return result


def finite_number(value: object) -> bool:
    """Check numeric type without converting arbitrarily large integers."""
    return type(value) is int or (type(value) is float and math.isfinite(value))


def at_least(record: dict, key: str, limit: int) -> bool:
    """Reject missing, boolean or malformed numeric evidence."""
    value = record.get(key)
    return finite_number(value) and value >= limit


def at_most(record: dict, key: str, limit: int) -> bool:
    """Require a finite, explicitly bounded numeric measurement."""
    value = record.get(key)
    return finite_number(value) and 0 <= value <= limit


def baseline_gaps(baseline: dict, analysis: dict, uart: dict) -> list[str]:
    """Identify physical coverage missing from the stored read-only capture."""
    issues = []
    if (type(baseline.get("sample_count")) is not int
            or baseline["sample_count"] < 120):
        issues.append("fewer_than_120_readonly_samples")
    if not at_least(baseline, "capture_seconds", 600):
        issues.append("fewer_than_600_seconds")
    if not at_most(baseline, "max_gap_s", 8):
        issues.append("telemetry_gap_exceeds_8_seconds")
    if baseline.get("lcd_frame_completion_counters_installed") is not True:
        issues.append("per_frame_completion_counters_missing")
    if baseline.get("physical_lcd_visual_flicker_accepted") is not True:
        issues.append("physical_visual_acceptance_missing")
    if analysis.get("capture_completed") is not True:
        issues.append("telemetry_capture_incomplete")
    return issues + uart_gaps(uart)


def uart_gaps(uart: dict) -> list[str]:
    """Require real profile samples with known and successful READY events."""
    issues = []
    profiles = uart.get("profiles")
    if type(profiles) is not int or profiles <= 0:
        issues.append("sampled_uart_profiles_missing")
    for field, issue in (
        ("profiles_without_ready", "sampled_uart_profiles_without_ready"),
        ("profiles_ready_unknown", "sampled_uart_readiness_unknown"),
    ):
        count = uart.get(field)
        if type(count) is not int or count != 0:
            issues.append(issue)
    return issues


def correlated_frame_gaps(frame: dict | None) -> list[str]:
    """Require actual frame confirmation and correlation metadata."""
    if frame is None:
        return ["physical_frame_confirmation_trace_missing"]
    issues = []
    if frame.get("source") != "device_readonly":
        issues.append("frame_trace_source_unverified")
    if type(frame.get("hardware_confirmed")) is not int or (
            frame["hardware_confirmed"] < 1):
        issues.append("hardware_frame_confirmation_missing")
    if frame.get("timestamp_alignment_verified") is not True:
        issues.append("frame_event_timestamp_alignment_missing")
    dropped = frame.get("dropped_events")
    if type(dropped) is not int or dropped != 0:
        issues.append("frame_capture_loss_not_excluded")
    if type(frame.get("unconfirmed_frames")) is not int or (
            frame["unconfirmed_frames"] != 0):
        issues.append("unconfirmed_frames_require_review")
    return issues


def utc_time(value: object) -> datetime | None:
    """Return a timezone-aware UTC timestamp, or None for invalid input."""
    if type(value) is not str or len(value) > 48:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if (parsed.tzinfo is None
            or parsed.utcoffset() != timezone.utc.utcoffset(parsed)):
        return None
    return parsed


def is_utc_time(value: object) -> bool:
    """Return whether the supplied value identifies an exact UTC time."""
    return utc_time(value) is not None


def session_id(record: dict) -> str | None:
    """Read the nonempty capture identifier assigned when recording began."""
    session = record.get("capture_session")
    if type(session) is not dict:
        return None
    value = session.get("id")
    return value if type(value) is str and value.strip() else None


def capture_window(record: dict) -> tuple[datetime, datetime] | None:
    """Read the original capture interval, not the time a report was made."""
    session = record.get("capture_session")
    if type(session) is not dict:
        return None
    start = utc_time(session.get("started_utc"))
    end = utc_time(session.get("ended_utc"))
    if start is None or end is None or start >= end:
        return None
    return start, end


def same_firmware(records: dict) -> bool:
    """Require exactly one explicit version across the five records."""
    versions = {
        "baseline": "physical_panel_version",
        "analysis": "version",
        "uart": "firmware_version",
        "frame": "firmware_version",
        "human": "observed_firmware_version",
    }
    values = [records[name].get(field) for name, field in versions.items()]
    return (all(type(value) is str and value.strip() for value in values)
            and all(value == values[0] for value in values))


def session_gaps(records: dict, telemetry_sha256: str | None) -> list[str]:
    """Tie reports to the same raw telemetry and overlapping observations."""
    if any(record is None for record in records.values()):
        return ["capture_session_evidence_incomplete"]
    gaps = []
    if not same_firmware(records):
        gaps.append("capture_session_firmware_mismatch")
    ids = [session_id(record) for record in records.values()]
    if None in ids or len(set(ids)) != 1:
        gaps.append("capture_session_id_unverified")
    baseline, analysis = records["baseline"], records["analysis"]
    if (type(telemetry_sha256) is not str
            or not re.fullmatch(r"[a-f0-9]{64}", telemetry_sha256)
            or baseline.get("trace_sha256") != telemetry_sha256
            or analysis.get("raw_sha256") != telemetry_sha256):
        gaps.append("capture_session_telemetry_sha256_mismatch")
    return gaps + capture_time_gaps(records)


def capture_time_gaps(records: dict) -> list[str]:
    """Check that a visual observation occurred while all sources recorded."""
    names = ("baseline", "analysis", "uart", "frame")
    windows = {name: capture_window(records[name]) for name in names}
    if any(period is None for period in windows.values()):
        return ["capture_session_window_missing"]
    gaps = []
    if windows["analysis"] != windows["baseline"]:
        gaps.append("capture_session_analysis_window_mismatch")
    start = max(period[0] for period in windows.values())
    end = min(period[1] for period in windows.values())
    if start >= end:
        return gaps + ["capture_session_windows_do_not_overlap"]
    marker = utc_time(records["human"].get("timestamp_utc"))
    if marker is None or not start <= marker <= end:
        gaps.append("visual_observation_outside_capture")
    first, last = windows["baseline"]
    if (last - first).total_seconds() < 600:
        gaps.append("capture_session_baseline_window_too_short")
    return gaps


def human_gaps(human: dict | None) -> list[str]:
    """Require explicit human visual evidence, never infer it from telemetry."""
    if human is None:
        return ["human_visual_record_missing"]
    issues = []
    if human.get("source") != "human_manual":
        issues.append("human_marker_source_unverified")
    if human.get("visual_no_flicker_accepted") is not True:
        issues.append("owner_visual_acceptance_missing")
    if not is_utc_time(human.get("timestamp_utc")):
        issues.append("human_event_time_missing")
    return issues


def readiness_report(gaps: list[str]) -> dict[str, Any]:
    """Return readiness only; never grant physical or release acceptance."""
    return {
        "status": "NO_GO" if gaps else "EVIDENCE_READY_MANUAL_REVIEW",
        "physical_flicker_fixed": False,
        "may_accept_firmware": False,
        "missing": gaps,
        "required_capture_samples": 120,
        "required_capture_seconds": 600,
        "note": "Readiness cannot replace physical human approval",
    }


def assess(baseline: dict, analysis: dict, uart: dict,
           frame: dict | None = None, human: dict | None = None,
           telemetry_sha256: str | None = None) -> dict[str, Any]:
    """Never auto-accept firmware even when supplied evidence is complete."""
    records = {
        "baseline": baseline, "analysis": analysis, "uart": uart,
        "frame": frame, "human": human,
    }
    if (any(type(x) is not dict for x in (baseline, analysis, uart))
            or any(x is not None and type(x) is not dict
                   for x in (frame, human))):
        return readiness_report(["invalid_evidence_object"])
    gaps = baseline_gaps(baseline, analysis, uart)
    gaps += correlated_frame_gaps(frame)
    gaps += human_gaps(human)
    gaps += session_gaps(records, telemetry_sha256)
    return readiness_report(gaps)


def parse_args() -> argparse.Namespace:
    """Offer only evidence paths and a new exclusive diagnostics output."""
    parser = argparse.ArgumentParser(description=__doc__)
    for key, path in DEFAULTS.items():
        parser.add_argument("--" + key, type=Path, default=path)
    parser.add_argument("--frame", type=Path)
    parser.add_argument("--human", type=Path)
    parser.add_argument(
        "--raw-telemetry", type=Path,
        help="Original JSONL capture used by the baseline and analysis",
    )
    parser.add_argument("--output", type=Path, help="New exclusive JSON report")
    return parser.parse_args()


def raw_telemetry_digest(path: Path | None) -> str | None:
    """Hash bounded raw telemetry and reject detected concurrent mutation."""
    if path is None:
        return None
    stream, before = open_evidence(path, RAW_LIMIT)
    with stream:
        digest = sha256()
        count = 0
        while chunk := stream.read(65536):
            count += len(chunk)
            if count > RAW_LIMIT:
                raise ValueError("Raw telemetry exceeds limit")
            digest.update(chunk)
        check_snapshot(before, os.fstat(stream.fileno()), count, RAW_LIMIT)
    return digest.hexdigest()


def publish_report(path: Path, report: dict) -> None:
    """Write a new private report exclusively and synchronize its bytes."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def main() -> int:
    """Classify evidence without device access or changing accepted release."""
    args = parse_args()
    try:
        inputs = [safe_object(getattr(args, key)) for key in DEFAULTS]
        frame = safe_object(args.frame) if args.frame else None
        human = safe_object(args.human) if args.human else None
        digest = raw_telemetry_digest(args.raw_telemetry)
        report = assess(*inputs, frame=frame, human=human, telemetry_sha256=digest)
        if args.output:
            publish_report(args.output, report)
    except (OSError, ValueError, RecursionError):
        logger.error("LCD_FLICKER_EVIDENCE=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("LCD_FLICKER_EVIDENCE={} blockers={} "
                "physical_acceptance=False",
                report["status"], len(report["missing"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
