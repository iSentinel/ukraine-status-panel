#!/usr/bin/env python3
"""Fail-closed negative tests for saved QR423 post-power RGB evidence."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/qr423-postpower-evidence.py"


def load_validator():
    """Load offline-only functions without running the CLI."""
    spec = importlib.util.spec_from_file_location("qr423evidence", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture():
    """Create synthetic 60-second data without accessing the device."""
    started = datetime(2026, 11, 13, 14, 0, tzinfo=timezone.utc)
    rows = [{"kind": "meta", "firmware": "0.115.423-dev",
             "read_only": True, "services_invoked": 0,
             "service_definitions_ignored": 93}]
    for index in range(13):
        rows.append({
            "kind": "sample",
            "utc": (started + timedelta(seconds=index * 5)).isoformat(),
            "values": {
                "RGB Late Frame Confirmations": 0.0,
                "RGB Hard Restart Attempts": 0.0,
                "LCD Logical Page Index": 0.0,
                "Uptime": float(1234 + index * 5)},
            "age_seconds": {
                "RGB Late Frame Confirmations": 1.0,
                "RGB Hard Restart Attempts": 1.0,
                "LCD Logical Page Index": 1.0,
                "Uptime": 1.0}})
    rows.append({"kind": "summary", "samples": 13,
                 "status": "PASS_TELEMETRY_NOT_OPTICAL",
                 "api_service_calls": 0})
    return rows


def rejects(validator, rows):
    """Require that corrupted telemetry fails closed."""
    try:
        validator.validate(rows)
    except (ValueError, KeyError, AttributeError, TypeError):
        return 1
    raise AssertionError("Corrupted RGB evidence passed")


def main():
    """Exercise false approvals, missing data and counter corruption."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validator = load_validator()
    baseline = fixture()
    result = validator.validate(baseline)
    assert result["status"] == "PASS_TELEMETRY_NOT_OPTICAL"
    assert result["no_optical_or_touch_acceptance"] is True
    count = 2
    cases = (
        (0, "firmware", "0.115.422-dev"),
        (0, "read_only", False),
        (0, "services_invoked", 1),
        (-1, "api_service_calls", 1),
        (-1, "status", "OPTICAL_PASS"),
        (-1, "samples", 14),
        (1, "utc", "2026-11-13T14:00:00"),
    )
    for index, key, value in cases:
        changed = deepcopy(baseline)
        changed[index][key] = value
        count += rejects(validator, changed)
    count += mutation_cases(validator, baseline)
    logger.info("QR423_RGB_EVIDENCE_NATIVE=PASS cases={} optical=False",
                count)


def mutation_cases(validator, baseline):
    """Reject stale age, reboot, RGB failures and truncated captures."""
    count = 0
    for name, value in (
        ("RGB Late Frame Confirmations", -1),
        ("RGB Hard Restart Attempts", float("nan")),
        ("LCD Logical Page Index", 128),
        ("Uptime", True),
    ):
        changed = deepcopy(baseline)
        changed[3]["values"][name] = value
        count += rejects(validator, changed)
    for key, value in (("RGB Late Frame Confirmations", 1),
                       ("RGB Hard Restart Attempts", 1),
                       ("Uptime", 1)):
        changed = deepcopy(baseline)
        changed[-2]["values"][key] = value
        count += rejects(validator, changed)
    changed = deepcopy(baseline)
    changed[2]["age_seconds"]["Uptime"] = 100
    count += rejects(validator, changed)
    count += rejects(validator, baseline[:-4])
    changed = deepcopy(baseline)
    changed[2]["utc"] = "2026-11-13T14:05:00+00:00"
    count += rejects(validator, changed)
    return count


if __name__ == "__main__":
    main()
