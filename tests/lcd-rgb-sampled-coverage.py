#!/usr/bin/env python3
"""Evaluate completed saved .422 RGB sample coverage, not LCD scanout."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from types import ModuleType

from loguru import logger


ROOT = Path(__file__).resolve().parent
EXPECTED = "0.115.422-dev"


def load(name: str, path: str) -> ModuleType:
    """Import the existing strict snapshot and RGB timeline validators."""
    spec = spec_from_file_location(name, ROOT / path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validated_snapshot(source: Path) -> tuple:
    """Parse complete RGB JSONL only from verified pinned bytes."""
    snapshot = load("usp_coverage_input", "lcd-session-compare.py")
    decoder = load("usp_coverage_timeline", "lcd-rgb-counter-timeline.py")
    payload = snapshot.read_source(source)
    snapshot.validate_jsonl(payload)
    meta, samples = decoder.parse_bytes(payload)
    if (meta.get("version") != EXPECTED or
            meta.get("read_only") is not True or
            meta.get("native_identity_checked") is not True):
        raise ValueError("Wrong physical version or capture provenance")
    return decoder, payload, meta, samples


def temporal_coverage(decoder: ModuleType, samples: list[dict]) -> tuple:
    """Calculate true timestamp span and largest observed sampling gap."""
    stamps = [decoder.parse_timestamp(row) for row in samples]
    if not stamps:
        raise ValueError("No completed RGB samples")
    intervals = [(right - left).total_seconds()
                 for left, right in zip(stamps, stamps[1:])]
    if any(gap <= 0 for gap in intervals):
        raise ValueError("Nonmonotonic RGB sample timestamps")
    return ((stamps[-1] - stamps[0]).total_seconds(),
            max(intervals, default=0))


def assess(path: Path) -> dict:
    """Verify the numeric sampling gate without physical acceptance."""
    decoder, payload, meta, samples = validated_snapshot(path)
    elapsed, gap = temporal_coverage(decoder, samples)
    timeline = decoder.analyze(meta, samples)
    sample_count = len(samples)
    counts_pass = sample_count >= 120 and elapsed >= 600 and gap <= 8
    counters_pass = (not timeline["anomalies"]
                     and timeline["hard_restart_attempt_increments"] == 0)
    return {
        "status": ("SAMPLED_COVERAGE_ONLY_NOT_VISUAL_ACCEPTANCE"
                   if counts_pass and counters_pass else
                   "NO_GO_SAMPLED_COVERAGE_OR_RGB_COUNTERS"),
        "expected_version": EXPECTED,
        "source_sha256": sha256(payload).hexdigest(),
        "source_bytes": len(payload),
        "sample_count": sample_count,
        "span_seconds": round(elapsed, 3),
        "max_gap_seconds": round(gap, 3),
        "minimum_samples": 120,
        "minimum_span_seconds": 600,
        "maximum_gap_seconds": 8,
        "sampling_gate_pass": counts_pass,
        "rgb_counters_gate_pass": counters_pass,
        "late_frame_increments": timeline["late_confirmation_increments"],
        "hard_restart_increments": timeline["hard_restart_attempt_increments"],
        "logical_page_changes": timeline["logical_page_changes"],
        "owner_visual_marker_present": False,
        "actual_lcd_frame_completion_proven": False,
        "flicker_absence_proven": False,
        "physical_firmware_accepted": False,
        "input_device_cryptographically_attested": False,
        "device_contacted": False,
    }


def main() -> None:
    """Write a new offline coverage report with fail-closed evidence status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Require unused output with existing parent directory")
    report = assess(args.trace)
    descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                         0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(report, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("RGB_SAMPLED_COVERAGE={} count={} elapsed={} gap={} "
                "visual_acceptance=False", report["status"],
                report["sample_count"], report["span_seconds"],
                report["max_gap_seconds"])


if __name__ == "__main__":
    main()
