#!/usr/bin/env python3
"""Inventory .422 saved RGB evidence without auto-accepting physical LCD."""

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
import re
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parent
EXPECTED = "0.115.422-dev"


def coverage_tool():
    """Load strict .422 saved-trace validator, not legacy .415 evidence."""
    spec = spec_from_file_location(
        "usp_422_readiness_coverage", ROOT / "lcd-rgb-sampled-coverage.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def snapshot_tool():
    """Load the no-follow bounded reader for saved UART evidence."""
    spec = spec_from_file_location(
        "usp_422_uart_saved_input", ROOT / "lcd-session-compare.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strict_uart_report(path):
    """Read a private JSON report through one immutable strict snapshot."""
    reader = snapshot_tool()
    payload = reader.read_source(path, maximum=65536)
    reader.check_json_depth(payload)
    try:
        report = json.loads(
            payload.decode("utf-8"), object_pairs_hook=reader.unique_object,
            parse_constant=reader.reject_constant,
            parse_float=reader.strict_float)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid saved UART evidence JSON") from exc
    if type(report) is not dict:
        raise ValueError("Saved UART evidence must be a JSON object")
    return report, payload, reader


def validate_uart_fields(report):
    """Refuse unqualified, mismatched or visually accepted UART claims."""
    fields = {
        "status": "UART_CAPTURE_PASS_PROBABLE_RESET_VISUAL_NO_GO",
        "firmware_version": EXPECTED, "post_uart_device_identity": EXPECTED,
        "visual_gate_status": "NO_GO_PHYSICAL_VISUAL_FRAME_EVIDENCE_MISSING",
    }
    if any(report.get(key) != value for key, value in fields.items()):
        raise ValueError("Saved UART evidence has an incompatible status")
    if report.get("owner_authorized_reset_risk") is not True:
        raise ValueError("UART authorization not documented")
    if report.get("owner_optical_visual_accepted") is not False:
        raise ValueError("UART report is not optical acceptance")
    for name, value in (("uart_baud", 460800), ("serial_writes", 0),
                        ("missing_ready_profiles", 0)):
        if type(report.get(name)) is not int or report[name] != value:
            raise ValueError("Invalid UART safety or readiness values")
    profiles = report.get("uart_timing_profiles")
    if type(profiles) is not int or profiles < 1:
        raise ValueError("Missing genuine sampled LVGL profiles")
    markers = report.get("critical_uart_markers")
    if (type(markers) is not dict or not markers
            or any(type(v) is not int or v != 0
                   for v in markers.values())):
        raise ValueError("Critical UART markers are unsafe")


def read_uart_evidence(report_path, raw_path, prior_report, prior_raw):
    """Verify independently pinned report and raw bytes without I/O to ESP."""
    report, payload, reader = strict_uart_report(report_path)
    report_digest = hashlib.sha256(payload).hexdigest()
    validate_prior_digest(prior_report, report_digest)
    raw = reader.read_source(raw_path, maximum=262144)
    raw_digest = hashlib.sha256(raw).hexdigest()
    validate_prior_digest(prior_raw, raw_digest)
    validate_prior_digest(report.get("raw_sha256"), raw_digest)
    validate_uart_fields(report)
    if type(report.get("bytes")) is not int or report["bytes"] != len(raw):
        raise ValueError("Saved UART byte count differs from original")
    return {
        "status": "SAMPLED_UART_LVGL_READY_NOT_PHYSICAL_SCANOUT",
        "report_sha256": report_digest, "raw_sha256": raw_digest,
        "profile_count": report["uart_timing_profiles"],
        "ready_missing": report["missing_ready_profiles"],
        "probable_reset_on_uart_open": (
            report.get("probable_reset_on_uart_open") is True),
        "flash_bytes_attested": False, "optical_acceptance": False,
    }


def gates(coverage, uart=None):
    """Separate observed sampled telemetry from absent optical evidence."""
    good = coverage["sampling_gate_pass"]
    continuous = coverage["rgb_counters_gate_pass"]
    late = coverage["late_frame_increments"]
    pages = coverage["logical_page_changes"]
    return {
        "saved_422_native_identity_claim": "RECORDED_NOT_CRYPTO_ATTESTED",
        "verified_source_snapshot_sha": "MATCHED_PRIOR_SAVED_SHA256",
        "minimum_120_samples_600s_max_gap_8s": (
            "PASS" if good else "NO_GO_INSUFFICIENT_COVERAGE"),
        "rgb_counter_continuity": (
            "PASS" if continuous else "NO_GO_COUNTER_DISCONTINUITY"),
        "rgb_late_confirmations": (
            "NONE_SAMPLED" if late == 0 else "REVIEW_NONZERO"),
        "sampled_page_changes": (
            "NOT_OBSERVED" if pages == 0 else "SAMPLED_ONLY_NOT_SCANOUT"),
        "physical_optical_frame_confirmation": "MISSING",
        "human_visual_flicker_observation": "MISSING",
        "human_page_transition_correlation": "MISSING",
        "uart_ready_timing_for_422": (
            "SAMPLED_LVGL_READY_NOT_SCANOUT" if uart else "NOT_VERIFIED"),
        "release_owner_approval": "NOT_CREATED",
    }


def validate_prior_digest(expected, actual):
    """Require a previously recorded canonical capture SHA256 match."""
    if (type(expected) is not str
            or re.fullmatch(r"[0-9a-f]{64}", expected) is None):
        raise ValueError("Require lowercase 64-character trusted SHA256")
    if actual != expected:
        raise ValueError("Saved .422 RGB capture SHA256 mismatches baseline")


def evaluate(trace, expected_sha256, uart=None):
    """Revalidate actual .422 JSONL, never reuse old .415 coverage reports."""
    report = coverage_tool().assess(trace)
    if report["expected_version"] != EXPECTED:
        raise ValueError("Wrong saved firmware version")
    validate_prior_digest(expected_sha256, report["source_sha256"])
    complete = report["sampling_gate_pass"] and report[
        "rgb_counters_gate_pass"]
    return {
        "schema": "usp-physical422-lcd-readiness-v1",
        "status": ("NO_GO_PHYSICAL_VISUAL_FRAME_EVIDENCE_MISSING"
                   if complete else "NO_GO_RGB_SAMPLE_OR_COUNTERS"),
        "expected_version": EXPECTED,
        "source_sha256": report["source_sha256"],
        "prior_saved_capture_sha256": expected_sha256,
        "prior_saved_capture_sha256_matched": True,
        "observations": {
            "sample_count": report["sample_count"],
            "span_seconds": report["span_seconds"],
            "max_gap_seconds": report["max_gap_seconds"],
            "late_rgb_increments": report["late_frame_increments"],
            "hard_restart_increments": report["hard_restart_increments"],
            "sampled_page_changes": report["logical_page_changes"],
        },
        "gates": gates(report, uart),
        "saved_uart_evidence": uart,
        "historical_415_evidence_merged": False,
        "source_was_saved_trace_only": True,
        "device_contacted": False,
        "physical_scanout_proven": False,
        "flicker_absence_proven": False,
        "owner_acceptance_recorded": False,
        "can_accept_firmware": False,
        "can_release_firmware": False,
        "next_evidence": (
            "Owner optical/page events and scanout proof" if uart else
            "Owner optical/page events, scanout and UART profiling"),
    }


def main():
    """Write exclusive private readiness inventory without hardware access."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument(
        "--expected-sha256", required=True,
        help="SHA256 previously recorded independently of this trace")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--uart-report", type=Path)
    parser.add_argument("--uart-raw", type=Path)
    parser.add_argument("--expected-uart-report-sha256")
    parser.add_argument("--expected-uart-raw-sha256")
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Output must be new in an existing directory")
    fields = (args.uart_report, args.uart_raw,
              args.expected_uart_report_sha256,
              args.expected_uart_raw_sha256)
    if any(value is not None for value in fields) and not all(
            value is not None for value in fields):
        parser.error("All four saved UART evidence flags are required")
    uart = (read_uart_evidence(*fields) if all(
        value is not None for value in fields) else None)
    report = evaluate(args.trace, args.expected_sha256, uart)
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("LCD_422_EVIDENCE_READINESS={} source_only=True "
                "can_accept=False", report["status"])


if __name__ == "__main__":
    main()
