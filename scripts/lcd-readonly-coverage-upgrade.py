#!/usr/bin/env python3
"""Recalculate LCD coverage from a real passive JSONL capture, never accept OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def finite(value: object) -> float:
    """Reject booleans, strings, Infinity and NaN in capture timing."""
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("Invalid passive measurement")
    return float(value)


def load_lines(path: Path) -> list:
    """Reject unsafe, unbounded or non-dictionary JSONL inputs."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected regular passive JSONL capture")
    if not 0 < path.stat().st_size < 2**21:
        raise ValueError("Invalid passive capture size")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len(rows) < 2 or any(type(x) is not dict for x in rows):
        raise ValueError("Missing valid passive samples")
    return rows


def coverage(rows: list, summary: dict, raw: Path) -> dict:
    """Validate all samples and monotonic timestamp continuity."""
    if summary.get("version") != "0.115.441-dev":
        raise ValueError("Unexpected physical firmware version")
    samples = [finite(row.get("elapsed_s")) for row in rows]
    indexes = [row.get("sample") for row in rows]
    if indexes != list(range(len(rows))):
        raise ValueError("Missing or duplicated sequence numbers")
    if any(b <= a for a, b in zip(samples, samples[1:])):
        raise ValueError("Non-monotonic capture time")
    stamps = [datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
              for row in rows]
    if any(item.tzinfo is None for item in stamps):
        raise ValueError("Missing timestamp offset")
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Non-monotonic UTC timestamp")
    seconds = samples[-1] - samples[0]
    if abs(seconds - finite(summary.get("seconds"))) > 1:
        raise ValueError("Capture and summary duration disagree")
    if len(rows) != summary.get("samples"):
        raise ValueError("Capture and summary sample count disagree")
    return {
        "sample_count": len(rows), "capture_seconds": seconds,
        "max_gap_s": max(b - a for a, b in zip(samples, samples[1:])),
        "physical_panel_version": "0.115.441-dev",
        "lcd_frame_completion_counters_installed": False,
        "physical_lcd_visual_flicker_accepted": False,
        "trace_sha256": sha256(raw.read_bytes()).hexdigest(),
        "note": "Passive one-page capture; not actual frame confirmation",
        "page_indices": summary.get("pages", []),
    }


def main() -> None:
    """Produce new, SHA-pinned evidence without contacting the panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.summary.is_symlink():
        raise ValueError("Summary must not be a symbolic link")
    summary = json.loads(args.summary.read_text())
    baseline = coverage(load_lines(args.raw), summary, args.raw)
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    data = {
        "baseline-441.json": baseline,
        "analysis-441.json": {
            "capture_completed": True,
            "status": "PASSIVE_COVERAGE_ONLY_NOT_VISUAL",
            "raw_sha256": baseline["trace_sha256"],
        },
        "uart-441.json": {
            "profiles_without_ready": None,
            "status": "NO_MATCHING_441_UART_EVIDENCE",
        },
    }
    for filename, payload in data.items():
        path = output / filename
        with path.open("x") as target:
            json.dump(payload, target, indent=2)
            target.write("\n")
    logger.info("R43308_441_COVERAGE=PASS samples={} seconds={:.3f} "
                "max_gap={:.3f} physical_acceptance=False",
                baseline["sample_count"], baseline["capture_seconds"],
                baseline["max_gap_s"])


if __name__ == "__main__":
    main()
