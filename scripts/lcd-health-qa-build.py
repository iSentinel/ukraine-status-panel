#!/usr/bin/env python3
"""Gate an isolated ESP32 LCD QA compile on live voltage and disk space."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ESPHOME = "/opt/esphome-2026.10.2/bin/esphome"
PROFILE = "firmware/ukraine-status-panel-lcd-health-stage-qa.yaml"


def valid_voltage_window(record):
    """Require measured elapsed and a recent monotonic finish."""
    fields = (
        "collection_started_monotonic_s",
        "collection_finished_monotonic_s",
        "collection_elapsed_s",
    )
    values = [record.get(field) for field in fields]
    if not all(type(value) in (int, float) and math.isfinite(value)
               for value in values):
        return False
    started, finished, elapsed = values
    measured = finished - started
    if not (54.5 <= measured <= 160.0):
        return False
    if abs(elapsed - round(measured, 3)) > 0.005:
        return False
    return 0.0 <= time.monotonic() - finished <= 15.0


def valid_voltage_evidence(path):
    """Reject absent, malformed or self-contradictory voltage reports."""
    try:
        if path.is_symlink() or path.stat().st_size > 4096:
            return False
        record = json.loads(path.read_text())
    except (OSError, ValueError, UnicodeError):
        return False
    if type(record) is not dict:
        return False
    samples = record.get("voltages")
    if type(samples) is not list or len(samples) != 12:
        return False
    if not all(type(v) in (int, float) and math.isfinite(v)
               and 207.0 < v < 253.0 for v in samples):
        return False
    spread = max(samples) - min(samples)
    if spread > 5.0:
        return False
    metadata = {
        "status": "GO_NORMAL_VOLTAGE_OBSERVED",
        "requested_samples": 12,
        "sample_interval_seconds": 5,
        "nominal_observation_span_seconds": 55,
        "normal_range_exclusive_v": [207.0, 253.0],
        "max_allowed_window_spread_v": 5.0,
        "advisory_only": True,
        "mains_supply_to_server_verified": False,
        "device_settings_changed": False,
        "build_triggered": False,
    }
    if any(type(record.get(key)) is not type(value) or
           record.get(key) != value for key, value in metadata.items()):
        return False
    if not valid_voltage_window(record):
        return False
    actual_spread = record.get("observed_window_spread_v")
    return (type(actual_spread) in (float, int) and
            abs(actual_spread - round(spread, 3)) < 0.00001)


def subprocess_runner(label, command, timeout):
    """Execute one approved local check, propagating its failure."""
    logger.info("QA_STAGE={}", label)
    try:
        result = subprocess.run(command, cwd=ROOT, check=False,
                                timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.error("{} failed: {}", label, type(error).__name__)
        return 2
    return result.returncode


def pipeline(build, evidence, runner):
    """Enforce all gates before compilation; never flash or upload."""
    checks = (
        ("VOLTAGE", [sys.executable,
                     "tests/shelly-build-voltage-preflight.py",
                     "--output", str(evidence)], 160),
        ("DISK", [sys.executable,
                  "tests/shelly-qa-build-space-guard.py"], 30),
        ("MAINS_XTENSA", [sys.executable,
                          "tests/mains-color-xtensa-syntax.py"], 110),
        ("CONFIG", [ESPHOME, "config", PROFILE], 120),
    )
    for label, command, timeout in checks:
        if runner(label, command, timeout) != 0:
            return "NO_GO_" + label
        if label == "VOLTAGE" and not valid_voltage_evidence(evidence):
            logger.error("Voltage report missing or invalid; no build")
            return "NO_GO_VOLTAGE_EVIDENCE"
    if not build:
        return "GO_PREFLIGHT_ONLY"
    compile_cmd = [ESPHOME, "compile", PROFILE]
    if runner("COMPILE", compile_cmd, 1250) != 0:
        return "FAIL_COMPILE"
    verification = [sys.executable,
                    "tests/lcd-health-qa-profile-static.py",
                    "--require-image"]
    if runner("GENERATED_IMAGE", verification, 90) != 0:
        return "NO_GO_GENERATED_IMAGE"
    return "QA_IMAGE_BUILT_NOT_AUTHORIZED_TO_FLASH"


def main():
    """Require explicit --build; otherwise just inspect preconditions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true",
                        help="Compile only if every read-only gate passes")
    parser.add_argument("--voltage-output", type=Path,
                        help="New JSON file for read-only voltage evidence")
    args = parser.parse_args()
    if args.build and args.voltage_output is None:
        parser.error("--build requires --voltage-output for audit evidence")
    if args.voltage_output and (args.voltage_output.exists() or
                               not args.voltage_output.parent.is_dir()):
        parser.error("Voltage output must be new in an existing directory")
    with TemporaryDirectory(prefix="usp-lcd-build-gate-") as folder:
        evidence = args.voltage_output or Path(folder) / "voltage.json"
        result = pipeline(args.build, evidence, subprocess_runner)
    if args.voltage_output:
        logger.info("QA_VOLTAGE_EVIDENCE={}", args.voltage_output)
    logger.info("LCD_QA_BUILD_WRAPPER={}", result)
    raise SystemExit(0 if result.startswith(("GO_", "QA_IMAGE_")) else 2)


if __name__ == "__main__":
    main()
