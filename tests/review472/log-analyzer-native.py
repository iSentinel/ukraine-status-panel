#!/usr/bin/env python3
"""Exercise synthetic memory window records; never contact the panel."""

import argparse
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
MODEL = runpy.run_path(str(ROOT / "scripts/memory-window472-analyze.py"))


def record(**updates):
    """Build a synthetic record with a stable context."""
    values = dict.fromkeys(MODEL["FIELDS"], 0)
    values.update(admission=1, captured=1, start_us=60000010,
                  internal_done=60000020, dma_done=60000030,
                  psram_done=60000040, end_us=60000050,
                  internal_free=30000, internal_largest=16000)
    values.update(updates)
    return ("MEMORY_WINDOW472 " + " ".join(
        f"{key}={value}" for key, value in values.items()) + "\n").encode()


def main():
    """Verify positive, missing, failure and tampered input cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    analyze = MODEL["analyze"]
    assert analyze(b"")["status"] == "NO_RECORDS"
    assert analyze(record())["status"] == "RECORDS_REVIEWABLE"
    assert analyze(record(status=6))["status"] == "DIAGNOSTIC_REVIEW_REQUIRED"
    variants = [record(captured=0), record(end_us=60004000),
                record(internal_largest=40000), record(page_after=1),
                record(late_after=1), record(status=8),
                record() + record(), record(status=6) + record(),
                record() + record() * 8, record()[:-12]]
    for bad in variants:
        try:
            analyze(bad)
        except ValueError:
            continue
        raise AssertionError("Invalid log accepted")
    logger.info("MEMORY472_LOG_NATIVE=PASS positive=3 negative=10")


if __name__ == "__main__":
    main()
