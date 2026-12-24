#!/usr/bin/env python3
"""Verify QR423 cross-session continuity rejects forged and stale evidence."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/qr423-cross-session-continuity.py"


def load_module():
    """Import source-only comparison functions without API calls."""
    spec = importlib.util.spec_from_file_location("qr423cross", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(start, uptime):
    """Generate a synthetic 13-sample trace for negative testing only."""
    rows = [{"kind": "meta", "firmware": "0.115.423-dev",
             "read_only": True, "services_invoked": 0,
             "service_definitions_ignored": 93}]
    for i in range(13):
        now = (start + timedelta(seconds=i * 5)).isoformat()
        values = {"RGB Late Frame Confirmations": 0.0,
                  "RGB Hard Restart Attempts": 0.0,
                  "LCD Logical Page Index": 0.0,
                  "Uptime": float(uptime + i * 5)}
        ages = {key: 2.0 for key in values}
        rows.append({"kind": "sample", "utc": now, "values": values,
                     "age_seconds": ages})
    rows.append({"kind": "summary", "samples": 13,
                 "status": "PASS_TELEMETRY_NOT_OPTICAL",
                 "api_service_calls": 0})
    return rows


def reject(module, before, after):
    """Return one passing negative case only if comparison refuses data."""
    try:
        module.compare(before, after)
    except (ValueError, TypeError, KeyError, AttributeError):
        return 1
    raise AssertionError("Forged cross-session continuity accepted")


def edit_all(rows, action):
    """Mutate an entire session while preserving internal monotonicity."""
    modified = deepcopy(rows)
    for item in modified:
        if item["kind"] == "sample":
            action(item)
    return modified


def check_cases(module, a, b):
    """Reject fake elapsed times, resets and hidden RGB counter changes."""
    count = 0
    for offset in (-5000, 30, -30):
        changed = edit_all(
            b, lambda row: row["values"].__setitem__(
                "Uptime", row["values"]["Uptime"] + offset))
        count += reject(module, a, changed)
    for name in ("RGB Late Frame Confirmations",
                 "RGB Hard Restart Attempts"):
        changed = edit_all(
            b, lambda row: row["values"].__setitem__(name, 1.0))
        count += reject(module, a, changed)
    count += reject(module, b, a)
    count += reject(module, a, a)
    changed = deepcopy(b)
    changed[0]["firmware"] = "0.115.422-dev"
    count += reject(module, a, changed)
    return count


def timing_cases(module, a, b):
    """Reject invalid wall gaps and manipulated report timestamps."""
    count = 0
    for seconds in (-3000, 30, 12000):
        changed = edit_all(
            b, lambda row: row.__setitem__(
                "utc", (datetime.fromisoformat(row["utc"])
                        + timedelta(seconds=seconds)).isoformat()))
        count += reject(module, a, changed)
    changed = deepcopy(b)
    changed[1]["utc"] = "2026-11-13T14:00:00"
    count += reject(module, a, changed)
    changed = deepcopy(b)
    changed[1]["age_seconds"]["Uptime"] = 99
    count += reject(module, a, changed)
    return count


def main():
    """Report native test counts without contacting hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    t0 = datetime(2026, 11, 13, 14, 0, tzinfo=timezone.utc)
    old = fixture(t0, 10000)
    new = fixture(t0 + timedelta(seconds=1800), 11800)
    result = module.compare(old, new)
    assert result["status"] == "PASS_SAMPLED_CONTINUITY_NOT_OPTICAL"
    assert result["reset_indicated_by_sampled_uptime"] is False
    assert result["formal_release_approved"] is False
    positive = deepcopy(new)
    positive[1]["values"]["LCD Logical Page Index"] = 1.0
    assert module.compare(old, positive)["status"] == result["status"]
    count = 4 + check_cases(module, old, new)
    count += timing_cases(module, old, new)
    logger.info("QR423_CROSS_SESSION_NATIVE=PASS cases={} device_io=0",
                count)


if __name__ == "__main__":
    main()
