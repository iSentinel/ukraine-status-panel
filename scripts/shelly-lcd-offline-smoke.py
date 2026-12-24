#!/usr/bin/env python3
"""Run compact offline Shelly/LCD QA checks without hardware or build actions."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import os
import sys
from time import monotonic
from tempfile import TemporaryDirectory

from loguru import logger

from engineering_qa_capture import capture, LOG_LIMIT


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ("artifacts/0.115.420-dev-r8-shelly-connection-20261106/"
            "installed-415-shelly-recovery-check-20261107-0657.json")
TESTS = (
    ("mains-header-native.py", ()),
    ("home-mains-header-source-static.py", ()),
    ("mains-color-xtensa-syntax.py", ()),
    ("shelly-production-readback-native.py", ()),
    ("shelly-production-readback-exit-native.py", ()),
    ("mains-online-evidence-native.py", ()),
    ("shelly-em50-live-parity-native.py", ()),
    ("shelly-offline-online-acceptance-native.py", ()),
    ("shelly-build-voltage-preflight-native.py", ()),
    ("shelly-build-window-native.py", ()),
    ("shelly-build-rpc-shape-native.py", ()),
    ("tryvoha-reference-contract-native.py", ()),
    ("tryvoha-json-envelope-native.py", ()),
    ("tryvoha-https-transport-native.py", ()),
    ("tryvoha-offline-pipeline-native.py", ()),
    ("tryvoha-bounded-contract-native.py", ()),
    ("tryvoha-runtime-readiness-static.py", ()),
    ("lcd-health-qa-build-native.py", ()),
    ("shelly-qa-build-space-guard-native.py", ()),
    ("lcd-health-qa-mains-parity-native.py", ()),
    ("lcd-health-qa-profile-static.py", ()),
    ("lcd-health-qa-telemetry-native.py", ()),
    ("lcd-health-qa-telemetry-xtensa.py", ()),
    ("lcd-qa-counter-quality-native.py", ()),
    ("lcd-qa-single-owner-static.py", ()),
    ("lcd-flush-outcome-native.py", ()),
    ("lcd-flush-path-evidence-static.py", ()),
    ("lcd-flicker-evidence-readiness-native.py", ()),
    ("lcd-frame-event-correlate-native.py", ()),
    ("lcd-frame-event-ring-native.py", ()),
    ("lcd-frame-spsc-handoff-native.py", ()),
    ("lcd-frame-spsc-jsonl-end-to-end.py", ()),
    ("lcd-frame-spsc-xtensa-syntax.py", ()),
    ("lcd-frame-freertos-xtensa-syntax.py", ()),
    ("lcd-uart-reset-risk-native.py", ()),
    ("lcd-switch-evidence-gate-native.py", ()),
    ("lvgl-rgb-native-diagnostics-static.py", ()),
    ("lcd-rgb-counter-timeline-native.py", ()),
    ("lcd-rgb-transition-observability-native.py", ()),
    ("manual-page-correlation-native.py", ()),
    ("manual-page-correlation-isolation-static.py", ()),
    ("lcd-page-transition-total-native.py", ()),
    ("lcd-page-counter-float32-native.py", ()),
    ("lcd-page-counter-quality-native.py", ()),
    ("lcd-page-pair-generation-native.py", ()),
    ("lcd-page-atomic-snapshot-native.py", ()),
    ("lcd-page-task-snapshot-producer-native.py", ()),
    ("lcd-page-navigation-parity-native.py", ()),
    ("lcd-page-switch-stress-native.py", ()),
    ("lcd-task-snapshot-header-native.py", ()),
    ("lcd-task-snapshot-header-xtensa.py", ()),
    ("lcd-freertos-mailbox-native.py", ()),
    ("lcd-freertos-mailbox-xtensa.py", ()),
    ("lcd-freertos-mailbox-isolation-static.py", ()),
    ("lcd-task-owner-guard-native.py", ()),
    ("lcd-task-owner-guard-xtensa.py", ()),
    ("lcd-task-owner-guard-isolation-static.py", ()),
    ("lcd-rgb-native-readonly-capture-native.py", ()),
    ("lcd-rgb-capture-analyze-pipeline-native.py", ()),
    ("lcd-rgb-native-failclosed-native.py", ()),
    ("future-physical-candidate-projection-static.py", ()),
    ("panel-battery-presence-native.py", ()),
    ("shelly-next-source-guard-native.py", ()),
    ("shelly-presentation-stage-native.py", ()),
    ("owner-readiness-missing-proof-native.py", ()),
    ("firmware-release-evidence-doctor-native.py", ()),
    ("regression-critical-registration-static.py", ()),
    ("shelly-offline-header-contract.py", ("--readback", EVIDENCE)),
    ("shelly-lcd-offline-smoke-native.py", ()),
)


def run_test(name: str, arguments: tuple[str, ...]) -> dict:
    """Run one local test with capped output and safe diagnostic metadata."""
    path = ROOT / "tests" / name
    if not path.is_file() or path.is_symlink():
        raise ValueError("Missing or unsafe test")
    started = monotonic()
    with TemporaryDirectory(prefix="usp-smoke-") as folder:
        code, reason = capture(
            [sys.executable, str(path), *arguments], ROOT, dict(os.environ),
            Path(folder) / "child.log", limit=LOG_LIMIT, timeout=90)
    success = code == 0 and reason == "exit"
    # Keep the historical output_tail key without retaining raw child output.
    tail = {"exit": "Child output omitted", "timeout": "Timeout after 90 seconds",
            "output_limit": "Output limit exceeded",
            "execution_error": "Child execution failed"}[reason]
    if reason == "timeout":
        code = 124
    return {
        "test": name, "result": "PASS" if success else "FAIL",
        "exit": code, "elapsed_s": round(monotonic() - started, 3),
        "output_tail": tail,
    }


def execute(out: Path | None) -> dict:
    """Produce per-step JSONL and PASS/FAIL summary without device writes."""
    records = []
    for name, arguments in TESTS:
        record = run_test(name, arguments)
        records.append(record)
        logger.info("{} {} {:.3f}s", record["result"], name,
                    record["elapsed_s"])
    passed = sum(item["result"] == "PASS" for item in records)
    summary = {
        "kind": "summary", "status": "PASS" if passed == len(records)
        else "FAIL", "passed": passed, "total": len(records),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "offline_no_network": True, "no_firmware_build_or_flash": True,
        "xtensa_syntax_only_compiler": True,
        "historical_offline_evidence_sha256": hashlib.sha256(
            (ROOT / EVIDENCE).read_bytes()).hexdigest(),
    }
    if out:
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record) + "\n")
            stream.write(json.dumps(summary) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    return summary


def main() -> None:
    """Run only selected source and synthetic QA checks, no live requests."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        help="New JSONL report path; never overwrite")
    parser.add_argument("--list", action="store_true",
                        help="List the allowlisted checks without running")
    args = parser.parse_args()
    if args.list:
        for name, _ in TESTS:
            print(name)
        return
    if args.output and (args.output.exists()
                        or not args.output.parent.is_dir()):
        parser.error("Output must be new and parent must already exist")
    report = execute(args.output)
    logger.info("SHELLY_LCD_OFFLINE_SMOKE={} {}/{}",
                report["status"], report["passed"], report["total"])
    raise SystemExit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
