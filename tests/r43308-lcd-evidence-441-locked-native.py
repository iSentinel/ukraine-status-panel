#!/usr/bin/env python3
"""Verify .441 capture binding and reject an unrelated UART observation."""

import argparse
from copy import deepcopy
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/r43308-lcd-evidence-441-locked.py"


def load():
    """Load the actual production evidence checker without its CLI."""
    spec = importlib.util.spec_from_file_location("lcd441_locked", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(operation, label: str) -> None:
    """Require corrupt provenance to fail before readiness assessment."""
    try:
        operation()
    except ValueError:
        return
    raise AssertionError(f"Unsafe evidence passed: {label}")


def negative_cases(gate, validator, baseline: dict, analysis: dict,
                   uart: dict, raw_digest: str) -> None:
    """Reject corrupt source hashes and cross-version UART readbacks."""
    wrong_version = dict(baseline, physical_panel_version="0.115.440-dev")
    reject(lambda: gate.verify_source(wrong_version, analysis, raw_digest),
           "wrong_firmware_version")
    wrong_capture = dict(baseline, trace_sha256="0" * 64)
    reject(lambda: gate.verify_source(wrong_capture, analysis, raw_digest),
           "wrong_raw_capture")
    wrong_analysis = dict(analysis, raw_sha256="f" * 64)
    reject(lambda: gate.verify_source(baseline, wrong_analysis, raw_digest),
           "wrong_analysis_capture")
    incomplete = dict(analysis, capture_completed=False)
    reject(lambda: gate.verify_source(baseline, incomplete, raw_digest),
           "incomplete_capture")
    older_uart = dict(uart, profiles_without_ready=0, status="PASS_412")
    old = gate.assess(baseline, analysis, older_uart, raw_digest, validator)
    assert old["same_version_uart"] is False
    assert not old["release_go"]
    bogus_uart = dict(uart, physical_panel_version="0.115.412-dev",
                      status="MATCHED_441_UART_VERIFIED",
                      profiles_without_ready=0)
    bogus = gate.assess(baseline, analysis, bogus_uart, raw_digest, validator)
    assert bogus["same_version_uart"] is False
    assert not bogus["may_accept_firmware"]


def main() -> None:
    """Exercise same-capture, wrong-version, missing-UART, and stale data."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load()
    validator = gate.readiness_module()
    folder = gate.BASE
    baseline = validator.safe_object(folder / "baseline-441.json")
    analysis = validator.safe_object(folder / "analysis-441.json")
    uart = validator.safe_object(folder / "uart-441.json")
    raw_digest = gate.sha_file(gate.RAW)
    valid = gate.assess(baseline, analysis, uart, raw_digest, validator)
    assert valid["capture_source_verified"]
    assert valid["sample_count"] >= 120
    assert valid["capture_seconds"] >= 600
    assert valid["same_version_uart"] is False
    assert "matching_441_uart_evidence_missing" in valid["missing"]
    assert valid["release_go"] is False
    negative_cases(gate, validator, baseline, analysis, uart, raw_digest)
    evidence = gate.collect()
    assert evidence["status"] == "NO_GO_HARDWARE_EVIDENCE_INCOMPLETE"
    assert len(evidence["input_sha256"]) == 3
    logger.info("R43308_LCD441_LOCKED_NATIVE=PASS valid_no_go=1 "
                "negative_cases=6 cross_version_uart_rejected=1 ota=0")


if __name__ == "__main__":
    main()
