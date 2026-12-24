#!/usr/bin/env python3
"""Correlate one human page switch with existing read-only RGB task samples."""

import argparse
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
from types import ModuleType

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
TIMELINE = ROOT / "tests/lcd-rgb-counter-timeline.py"
VALID_PAGES = ("Home", "Map", "Weather", "Settings", "Spotify")


PINNED_YAML = ROOT / (
    "firmware/ukraine-status-panel-physical-candidate-0.115.422-dev.yaml"
)
PINNED_SHA256 = (
    "a4db6e36a3926996085f5eaf2f0766037eb39"
    "e107ea9c32955c6d7234987cc59"
)
MAX_PAGE_AGE_S = 15
MAX_PAGE_SAMPLE_GAP_S = 15
PAGE_GROUPS = {
    "Home": ("page_home",),
    "Map": ("page_map", "page_map_full"),
    "Weather": (
        "page_weather", "page_weather_full", "page_weather_hourly",
        "page_weather_daily", "page_weather_details",
    ),
    "Settings": ("page_settings",),
    "Spotify": ("page_spotify",),
}


def page_indices(path: Path = PINNED_YAML) -> dict[str, set[int]]:
    """Resolve installed .422 LVGL page indices from pinned YAML order."""
    content = secure_capture_reader().read_source(path, maximum=1000000)
    if sha256(content).hexdigest() != PINNED_SHA256:
        raise ValueError("Pinned .422 YAML fingerprint mismatch")
    pages = re.findall(
        rb"(?m)^      - id: (page_[A-Za-z0-9_]+)\s*$", content
    )
    names = [page.decode("ascii") for page in pages]
    if len(names) != 16 or len(set(names)) != 16:
        raise ValueError("Unexpected pinned .422 page layout")
    groups = {
        key: {i for i, name in enumerate(names) if name in wanted}
        for key, wanted in PAGE_GROUPS.items()
    }
    if any(len(value) != len(PAGE_GROUPS[key])
           for key, value in groups.items()):
        raise ValueError("Required pinned .422 page group unavailable")
    return groups


def page_pair_state(times: list[datetime], pages: list[int], ages: list[float],
                    event: datetime, from_indices: set[int],
                    to_indices: set[int]) -> str:
    """Require a fresh sampled pair with no large timing gap."""
    nearby = False
    weak_pair = False
    for index in range(1, len(pages)):
        delay = (times[index] - event).total_seconds()
        if pages[index] == pages[index - 1] or not 0 <= delay <= 20:
            continue
        nearby = True
        if pages[index - 1] not in from_indices:
            continue
        if pages[index] not in to_indices:
            continue
        gap = (times[index] - times[index - 1]).total_seconds()
        if (gap <= MAX_PAGE_SAMPLE_GAP_S
                and max(ages[index - 1:index + 1]) <= MAX_PAGE_AGE_S):
            return "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT"
        weak_pair = True
    if weak_pair:
        return "NO_GO_PAGE_TELEMETRY_STALE_OR_GAPPED"
    if nearby:
        return "NO_GO_SAMPLED_PAGE_PAIR_MISMATCH"
    return "NO_GO_HUMAN_SWITCH_UNOBSERVED_BY_SAMPLED_INDEX"


def counter_continuity_gate(decoder: ModuleType, meta: dict,
                            rows: list[dict]) -> str | None:
    """Reject inconsistent RGB counters and any recorded hard restart."""
    timeline = decoder.analyze(meta, rows)
    if timeline["anomalies"]:
        return "NO_GO_RGB_COUNTER_DISCONTINUITY"
    if timeline["hard_restart_attempt_increments"] > 0:
        return "NO_GO_RGB_HARD_RESTART_OBSERVED"
    return None


def parse_args() -> argparse.Namespace:
    """Require a complete trace, explicit manual marker and new output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--marker", type=Path, required=True)
    parser.add_argument("--expected-trace-sha256", required=True,
                        help="SHA256 recorded at original physical capture")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (not args.trace.is_file() or not args.marker.is_file()
            or args.trace.is_symlink() or args.marker.is_symlink()
            or args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Trace and marker must exist; output must be unused")
    return args


def base_analyzer() -> ModuleType:
    """Reuse the strict complete RGB JSONL decoder."""
    spec = spec_from_file_location("usp_manual_rgb_timeline", TIMELINE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def secure_capture_reader() -> ModuleType:
    """Use the already-tested pinned, strict saved trace reader."""
    source = ROOT / "tests/lcd-session-compare.py"
    spec = spec_from_file_location("usp_owner_secure_reader", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot_inputs(trace: Path, marker: Path, reader: ModuleType) -> tuple:
    """Validate saved bytes and decode the marker without temporary files."""
    trace_bytes = reader.read_source(trace)
    marker_bytes = reader.read_source(marker, maximum=8192)
    reader.validate_jsonl(trace_bytes)
    reader.check_json_depth(marker_bytes)
    try:
        obj = json.loads(marker_bytes, object_pairs_hook=reader.unique_object,
                         parse_constant=reader.reject_constant,
                         parse_float=reader.strict_float)
    except (UnicodeDecodeError, json.JSONDecodeError,
            RecursionError) as exc:
        raise ValueError("Invalid owner marker JSON") from exc
    if type(obj) is not dict:
        raise ValueError("Owner marker must be a JSON object")
    return trace_bytes, marker_bytes, obj


def read_marker(value: dict) -> tuple[dict, datetime]:
    """Reject fabricated, incomplete or wrong-source owner markers."""
    if type(value) is not dict:
        raise ValueError("Owner marker must be a JSON object")
    if (value.get("kind") != "human_page_transition_marker"
            or value.get("source") != "owner_manual_input"
            or value.get("observed") not in
            ("no_flicker_seen", "flicker_seen", "not_evaluated")
            or value.get("from_page") not in VALID_PAGES
            or value.get("to_page") not in VALID_PAGES
            or value["from_page"] == value["to_page"]
            or value.get("device_contacted") is not False):
        raise ValueError("Missing explicit human page switch")
    stamp = value.get("timestamp_utc")
    if type(stamp) is not str or not 1 <= len(stamp) <= 48:
        raise ValueError("Invalid manual timestamp")
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Manual timestamp missing UTC offset")
    return value, moment


def inspect_snapshot(trace: bytes, marker: dict) -> dict:
    """Classify observational correlation, never confirm physical scanout."""
    decoder = base_analyzer()
    meta, rows = decoder.parse_bytes(trace)
    if (meta.get("read_only") is not True
            or meta.get("version") != "0.115.422-dev"
            or meta.get("native_identity_checked") is not True):
        raise ValueError("Expected authenticated .422 read-only trace")
    times = [decoder.parse_timestamp(item) for item in rows]
    if any(right <= left for left, right in zip(times, times[1:])):
        raise ValueError("RGB sample timestamps must be strictly increasing")
    item, event = read_marker(marker)
    counter_gate = counter_continuity_gate(decoder, meta, rows)
    if event < times[0] or event > times[-1]:
        state = "NO_GO_HUMAN_EVENT_OUTSIDE_RGB_CAPTURE"
    elif counter_gate:
        state = counter_gate
    else:
        pages = [decoder.sample_values(row)[2] for row in rows]
        ages = [row["age_s"]["LCD Logical Page Index"] for row in rows]
        groups = page_indices()
        state = page_pair_state(
            times, pages, ages, event, groups[item["from_page"]],
            groups[item["to_page"]],
        )
    return {
        "status": state,
        "manual": item, "source_samples": len(rows),
        "source_page_refresh_seconds": 10,
        "fast_aba_alias_risk": True,
        "human_report_not_independent_optical_proof": True,
        "automated_flicker_absence_proven": False,
        "device_contacted": False,
    }


def inspect(trace: Path, marker: Path, expected_trace_sha256: str) -> dict:
    """Correlate immutable strict snapshots and hash exactly those bytes."""
    if (type(expected_trace_sha256) is not str or re.fullmatch(
            r"[a-f0-9]{64}", expected_trace_sha256) is None):
        raise ValueError("Expected prior physical RGB trace SHA256 required")
    reader = secure_capture_reader()
    trace_bytes, marker_bytes, marker_obj = snapshot_inputs(trace, marker, reader)
    actual_sha256 = sha256(trace_bytes).hexdigest()
    if actual_sha256 != expected_trace_sha256:
        raise ValueError("Original physical RGB trace SHA256 mismatch")
    result = inspect_snapshot(trace_bytes, marker_obj)
    result["trace_sha256"] = actual_sha256
    result["prior_trace_sha256_matched"] = True
    result["marker_sha256"] = sha256(marker_bytes).hexdigest()
    return result


def main() -> int:
    """Save a non-overwriting source-only correlation report."""
    args = parse_args()
    try:
        evidence = inspect(args.trace, args.marker, args.expected_trace_sha256)
        raw = (json.dumps(evidence, indent=2, ensure_ascii=False,
                          allow_nan=False) + "\n").encode("utf-8")
        descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                             0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, ValueError, RecursionError, OverflowError):
        logger.error("MANUAL_PAGE_RGB_CORRELATION=INVALID_INPUT_OR_OUTPUT")
        return 2
    logger.info("MANUAL_PAGE_RGB_CORRELATION={}", evidence["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
