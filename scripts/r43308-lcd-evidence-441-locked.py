#!/usr/bin/env python3
"""Bind saved .441 LCD telemetry to its source; keep hardware release NO_GO."""

import argparse
from datetime import datetime
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-dma-investigation-20261118/441-coverage-revalidated"
RAW = ROOT / "artifacts/review433-power-timeline-20261118/441-lcd-observation.jsonl"
READINESS = ROOT / "scripts/lcd-flicker-evidence-readiness.py"
VERSION = "0.115.441-dev"


def readiness_module():
    """Reuse the existing strict evidence validator without its CLI."""
    spec = importlib.util.spec_from_file_location("lcd_evidence", READINESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha_file(path: Path) -> str:
    """Hash read-only input, rejecting links and changed file metadata."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe or missing evidence input")
    before = path.stat()
    hasher = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("Evidence changed while reading")
    return hasher.hexdigest()


def verify_source(baseline: dict, analysis: dict, raw_digest: str) -> None:
    """Require the original .441 source and analysis of the same capture."""
    if baseline.get("physical_panel_version") != VERSION:
        raise ValueError("Different physical panel version")
    if (baseline.get("trace_sha256") != raw_digest
            or analysis.get("raw_sha256") != raw_digest):
        raise ValueError("Telemetry and analysis source hashes differ")
    if analysis.get("capture_completed") is not True:
        raise ValueError("LCD capture is incomplete")


def assess(baseline: dict, analysis: dict, uart: dict,
           raw_digest: str, validator) -> dict:
    """Block old UART evidence even when the telemetry duration passes."""
    verify_source(baseline, analysis, raw_digest)
    core = validator.assess(
        baseline, analysis, uart, telemetry_sha256=raw_digest
    )
    matching_uart = (
        uart.get("physical_panel_version") == VERSION
        and uart.get("status") == "MATCHED_441_UART_VERIFIED"
        and not validator.uart_gaps(uart)
    )
    reasons = list(core["missing"])
    if not matching_uart:
        reasons.append("matching_441_uart_evidence_missing")
    return {
        "stage": "R433-08-SAME-VERSION-LCD-441",
        "status": "NO_GO_HARDWARE_EVIDENCE_INCOMPLETE",
        "capture_source_verified": True,
        "readback_version": VERSION,
        "sample_count": baseline.get("sample_count"),
        "capture_seconds": baseline.get("capture_seconds"),
        "raw_trace_sha256": raw_digest,
        "same_version_uart": matching_uart,
        "missing": sorted(set(reasons)),
        "physical_flicker_fixed": False,
        "may_accept_firmware": False,
        "release_go": False,
        "ota_attempts": 0,
        "device_contact": False,
    }


def collect():
    """Check all available .441 files without a new device capture."""
    validator = readiness_module()
    baseline_path = BASE / "baseline-441.json"
    analysis_path = BASE / "analysis-441.json"
    uart_path = BASE / "uart-441.json"
    baseline = validator.safe_object(baseline_path)
    analysis = validator.safe_object(analysis_path)
    uart = validator.safe_object(uart_path)
    result = assess(baseline, analysis, uart, sha_file(RAW), validator)
    result["timestamp"] = datetime.now().astimezone().isoformat()
    result["input_sha256"] = {
        "baseline": sha_file(baseline_path),
        "analysis": sha_file(analysis_path),
        "uart": sha_file(uart_path),
    }
    return result


def main() -> None:
    """Write an exclusive report, never changing the panel or firmware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collect()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    logger.info("R43308_441_EVIDENCE={} capture=PASS uart={} "
                "blockers={} ota=0", report["status"],
                report["same_version_uart"], len(report["missing"]))


if __name__ == "__main__":
    main()
