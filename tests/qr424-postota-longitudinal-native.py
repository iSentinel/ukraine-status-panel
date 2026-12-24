#!/usr/bin/env python3
"""Exercise strict QR424 cross-session evidence with injected bad samples."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/qr424-postota-longitudinal.py"
TRACE = (ROOT / "artifacts/0.115.424-dev-map-guard-owner-ota-20261113"
         / "postboot-rgb-60s.jsonl")


def source():
    """Load production evidence analyzer without issuing any API calls."""
    spec = importlib.util.spec_from_file_location("qr424_safety", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shifted(rows, seconds=150):
    """Build a positive second session with exact clock/uptime alignment."""
    result = deepcopy(rows)
    for row in result:
        if row["kind"] == "sample":
            time = datetime.fromisoformat(row["utc"])
            row["utc"] = (time + timedelta(seconds=seconds)).isoformat()
            row["values"]["Uptime"] += seconds
    return result


def check_bad(module, first, second, action):
    """Require mutations to fail instead of silently producing PASS."""
    broken = deepcopy(second)
    action(broken)
    try:
        module.compare(first, broken)
    except (AssertionError, ValueError, KeyError, TypeError):
        return 1
    raise AssertionError("Malformed QR424 evidence was accepted")


def run_cases(module, rows):
    """Check version, age, counters, timestamps and uptime integrity."""
    second = shifted(rows)
    older, newer, gap, uptime = module.compare(rows, second)
    assert older["samples"] == newer["samples"] == 13
    assert 0 < gap <= 14400 and abs(gap - uptime) < 0.5
    sample = 1
    actions = (
        lambda x: x[0].update(firmware="0.115.423-dev"),
        lambda x: x[0].update(services_invoked=1),
        lambda x: x[1]["age_seconds"].update(Uptime=99),
        lambda x: x[1]["values"].update(Uptime=-1),
        lambda x: x[1]["values"].update(**{"RGB Late Frame Confirmations": 1}),
        lambda x: x[-1].update(api_service_calls=1),
        lambda x: x[-1].update(samples=7),
        lambda x: x.__delitem__(-2),
        lambda x: x[sample].update(utc="2026-11-13T19:00:00"),
        lambda x: x[sample]["values"].update(Uptime=0),
        lambda x: x[sample]["values"].update(
            **{"RGB Hard Restart Attempts": 1}),
    )
    total = 1
    for action in actions:
        total += check_bad(module, rows, second, action)
    for gap in (-200, 16000):
        total += check_bad(module, rows, second,
                           lambda x: change_clock(x, gap))
    total += check_bad(module, rows, second, change_counter)
    total += check_bad(module, rows, second, change_firmware)
    return total


def change_clock(rows, seconds):
    """Change all timestamps, without changing uptime, to mimic a reset."""
    for row in rows:
        if row["kind"] == "sample":
            time = datetime.fromisoformat(row["utc"])
            row["utc"] = (time + timedelta(seconds=seconds)).isoformat()


def change_counter(rows):
    """Forge a valid in-session but inter-session RGB counter increment."""
    for row in rows:
        if row["kind"] == "sample":
            row["values"]["RGB Late Frame Confirmations"] = 1


def change_firmware(rows):
    """Mix incompatible .423 and .424 sessions."""
    rows[0]["firmware"] = "0.115.423-dev"


def main():
    """Run safe source-only positive and negative consistency cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    rows = [json.loads(line) for line in TRACE.read_text().splitlines()]
    count = run_cases(source(), rows)
    assert count == 16
    logger.info("QR424_POSTOTA_LONGITUDINAL_NATIVE=PASS cases={} "
                "no_device_contact", count)


if __name__ == "__main__":
    main()
