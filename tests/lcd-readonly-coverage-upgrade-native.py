#!/usr/bin/env python3
"""Test passive LCD evidence validation with reproducible synthetic samples."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lcd-readonly-coverage-upgrade.py"


def load():
    """Load the exact project coverage validator, not a duplicate model."""
    spec = importlib.util.spec_from_file_location("lcd_coverage", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(callback) -> None:
    """Require all corrupted capture variants to fail validation."""
    try:
        callback()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError("Invalid passive LCD evidence was accepted")


def synthetic() -> list:
    """Make exactly 121 immutable-shaped records over 600 seconds."""
    start = datetime(2026, 11, 18, 11, 12, tzinfo=timezone.utc)
    return [
        {"sample": index, "elapsed_s": index * 5.0,
         "at": (start + timedelta(seconds=5 * index)).isoformat(),
         "values": {"LCD Logical Page Index": 2.0}}
        for index in range(121)
    ]


def mutations(rows: list, summary: dict) -> list:
    """Return six independent malformed timeline variants."""
    cases = []
    for field, value in (("sample", 9), ("elapsed_s", 0),
                         ("at", "2026-11-18T00:00:00+00:00"),
                         ("elapsed_s", float("nan"))):
        modified = deepcopy(rows)
        modified[10][field] = value
        cases.append((modified, summary))
    cases.append((rows, dict(summary, version="0.115.442-dev")))
    cases.append((rows, dict(summary, samples=120)))
    return cases


def verify(model, path: Path) -> int:
    """Validate an independent fixture and six contradictory mutations."""
    rows = synthetic()
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    summary = {"version": "0.115.441-dev", "samples": 121,
               "seconds": 600.0, "pages": [2.0]}
    original = model.coverage(model.load_lines(path), summary, path)
    assert original["sample_count"] == 121
    assert original["capture_seconds"] == 600
    assert original["max_gap_s"] == 5.0
    assert not original["lcd_frame_completion_counters_installed"]
    assert not original["physical_lcd_visual_flicker_accepted"]
    for samples, altered in mutations(rows, summary):
        reject(lambda samples=samples, altered=altered:
               model.coverage(samples, altered, path))
    return 6


def main() -> None:
    """Exercise CLI-compatible code entirely offline without a device."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-r43308-coverage-") as folder:
        negative = verify(load(), Path(folder) / "synthetic.jsonl")
    logger.info("R43308_441_COVERAGE_NATIVE=PASS "
                "synthetic_samples=121 negative_mutants={} ota=0", negative)


if __name__ == "__main__":
    main()
