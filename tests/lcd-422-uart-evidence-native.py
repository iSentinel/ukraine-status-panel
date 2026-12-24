#!/usr/bin/env python3
"""Validate SHA-pinned saved .422 UART evidence without any device access."""

import argparse
from copy import deepcopy
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parent


def load(name, filename):
    """Load saved-evidence analyzers, not their CLI entry points."""
    spec = spec_from_file_location(name, ROOT / filename)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_report(path, data):
    """Write one test-only UART evidence object and return its digest."""
    path.write_text(json.dumps(data, indent=2) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_inputs(folder):
    """Create local synthetic UART bytes and an independent report."""
    raw = folder / "uart.raw"
    raw.write_bytes(b"LVGL_FLUSH_WAIT_PROFILE wait_ms=0\n" * 4)
    report = folder / "uart-report.json"
    body = {
        "status": "UART_CAPTURE_PASS_PROBABLE_RESET_VISUAL_NO_GO",
        "firmware_version": "0.115.422-dev",
        "post_uart_device_identity": "0.115.422-dev",
        "visual_gate_status": "NO_GO_PHYSICAL_VISUAL_FRAME_EVIDENCE_MISSING",
        "owner_authorized_reset_risk": True,
        "owner_optical_visual_accepted": False,
        "uart_baud": 460800, "serial_writes": 0,
        "missing_ready_profiles": 0, "uart_timing_profiles": 4,
        "critical_uart_markers": {"panic": 0, "brownout": 0},
        "bytes": raw.stat().st_size,
        "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
        "probable_reset_on_uart_open": True,
    }
    return raw, report, body


def expect_rejection(action):
    """Require invalid evidence to fail before any LCD acceptance."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Unsafe saved UART evidence was accepted")


def positive_case(checker, fixture, folder, raw, report, body):
    """Record sampled LVGL READY while keeping optical release NO_GO."""
    uart_hash = write_report(report, body)
    evidence = checker.read_uart_evidence(
        report, raw, uart_hash, body["raw_sha256"])
    assert evidence["status"] == (
        "SAMPLED_UART_LVGL_READY_NOT_PHYSICAL_SCANOUT")
    assert evidence["profile_count"] == 4
    assert not evidence["optical_acceptance"]
    rgb = folder / "rgb.jsonl"
    fixture.write(rgb, fixture.make_rows())
    digest = hashlib.sha256(rgb.read_bytes()).hexdigest()
    verdict = checker.evaluate(rgb, digest, evidence)
    assert verdict["gates"]["uart_ready_timing_for_422"] == (
        "SAMPLED_LVGL_READY_NOT_SCANOUT")
    assert verdict["status"] == "NO_GO_PHYSICAL_VISUAL_FRAME_EVIDENCE_MISSING"
    assert not verdict["can_accept_firmware"]
    return 1


def semantic_negative_cases(checker, raw, report, body):
    """Reject forged UART authorization, version, READY and health."""
    cases = [
        ("status", "PASS"), ("firmware_version", "0.115.415-dev"),
        ("post_uart_device_identity", "0.115.414-dev"),
        ("visual_gate_status", "ACCEPTED"),
        ("owner_authorized_reset_risk", False),
        ("owner_optical_visual_accepted", True), ("uart_baud", 115200),
        ("serial_writes", 1), ("missing_ready_profiles", 1),
        ("uart_timing_profiles", 0),
        ("critical_uart_markers", {"panic": 1}),
        ("bytes", len(raw.read_bytes()) + 1),
    ]
    count = 0
    for field, value in cases:
        forged = deepcopy(body)
        forged[field] = value
        digest = write_report(report, forged)
        count += expect_rejection(lambda: checker.read_uart_evidence(
            report, raw, digest, body["raw_sha256"]))
    write_report(report, body)
    return count


def file_negative_cases(checker, folder, raw, report, body):
    """Reject stale digests, changed bytes, links and ambiguous JSON."""
    digest = write_report(report, body)
    expected_raw = body["raw_sha256"]
    count = expect_rejection(lambda: checker.read_uart_evidence(
        report, raw, "0" * 64, expected_raw))
    count += expect_rejection(lambda: checker.read_uart_evidence(
        report, raw, digest, "0" * 64))
    changed = folder / "changed.raw"
    changed.write_bytes(raw.read_bytes() + b"tampered")
    count += expect_rejection(lambda: checker.read_uart_evidence(
        report, changed, digest, expected_raw))
    link = folder / "linked-report"
    link.symlink_to(report)
    count += expect_rejection(lambda: checker.read_uart_evidence(
        link, raw, digest, expected_raw))
    link_raw = folder / "linked-raw"
    link_raw.symlink_to(raw)
    count += expect_rejection(lambda: checker.read_uart_evidence(
        report, link_raw, digest, expected_raw))
    report.write_text(json.dumps(body)[:-1] + ',"status":"PASS"}')
    malformed = hashlib.sha256(report.read_bytes()).hexdigest()
    count += expect_rejection(lambda: checker.read_uart_evidence(
        report, raw, malformed, expected_raw))
    report.write_text(json.dumps(body)[:-1] + ',"unused":NaN}')
    nonfinite = hashlib.sha256(report.read_bytes()).hexdigest()
    count += expect_rejection(lambda: checker.read_uart_evidence(
        report, raw, nonfinite, expected_raw))
    return count


def main():
    """Run synthetic UART evidence checks without opening a serial port."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checker = load("usp422readiness_uart", "lcd-422-evidence-readiness.py")
    fixture = load("usp422rgbfixture", "lcd-rgb-sampled-coverage-native.py")
    with TemporaryDirectory(prefix="usp-422-uart-evidence-") as directory:
        folder = Path(directory)
        raw, report, body = make_inputs(folder)
        total = positive_case(checker, fixture, folder, raw, report, body)
        total += semantic_negative_cases(checker, raw, report, body)
        total += file_negative_cases(checker, folder, raw, report, body)
    logger.info("LCD_422_UART_SAVED_EVIDENCE_NATIVE=PASS cases={} "
                "uart_opened=False optical_acceptance=False", total)


if __name__ == "__main__":
    main()
