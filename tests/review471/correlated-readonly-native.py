#!/usr/bin/env python3
"""Synthetic checks for per-metric freshness; never contact a device."""

import argparse
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
MODEL = runpy.run_path(str(ROOT / "scripts/panel-471-correlated-readonly.py"))


def check():
    """Check distinct receipt ages, stale and incomplete records."""
    names = MODEL["NAMES"]
    values = dict.fromkeys(names, 1)
    updates = dict.fromkeys(names, 95.0)
    updates["Internal DMA Largest Block"] = 86.0
    row = MODEL["snapshot"](values, updates, 100.0)
    assert row["age_s"]["Internal DMA Largest Block"] == 14
    assert row["age_s"]["Uptime"] == 5
    cases = [
        (dict(values, Uptime=float("nan")), updates),
        ({k: v for k, v in values.items() if k != "Uptime"}, updates),
        (values, dict(updates, Uptime=50)),
        (values, dict(updates, Uptime=101)),
    ]
    for invalid_values, invalid_times in cases:
        try:
            MODEL["snapshot"](invalid_values, invalid_times, 100.0)
        except ValueError:
            continue
        raise AssertionError("Invalid observation accepted")
    logger.info("CORRELATED471_NATIVE=PASS positive=1 negatives=4")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()
