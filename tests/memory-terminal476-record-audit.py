#!/usr/bin/env python3
"""Independently audit .476 reduced-scope records, including partial results."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics

from loguru import logger


def load_gate(version):
    """Use the frozen version-specific gate rather than duplicate its schema."""
    patch = {"0.115.475-dev": 475, "0.115.476-dev": 476}[version]
    path = Path(__file__).with_name(f"memory-terminal{patch}-boot-gate.py")
    spec = importlib.util.spec_from_file_location("record_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def records(data, gate):
    """Report each valid success and flag malformed or non-success records."""
    previous_end = -1
    rows = []
    invalid = []
    for index, record in enumerate(data["memory_logs"]):
        end = gate.valid_record(record, previous_end)
        if end is None:
            invalid.append(index)
            continue
        values = dict(zip(gate.LOG_FIELDS, map(
            int, gate.LOG.fullmatch(record["record"]).groups())))
        start = values["start_us"]
        internal = values["internal_done"]
        dma = values["dma_done"]
        psram = values["psram_free_done"]
        rows.append({
            "index": index, "start_us": start, "end_us": end,
            "internal_us": internal - start, "dma_us": dma - internal,
            "psram_free_us": psram - dma, "tail_us": end - psram,
            "total_us": end - start,
        })
        previous_end = end
    return rows, invalid


def audit(data):
    """Do not promote a partial session or infer an exact poll timestamp."""
    gate = load_gate(data["version"])
    rows, invalid = records(data, gate)
    intervals = [b["start_us"] - a["start_us"]
                 for a, b in zip(rows, rows[1:])]
    totals = [row["total_us"] for row in rows]
    terminal = data["terminal"]
    log_integrity = (not invalid and data.get("log_rejected") == 0
                     and data.get("log_overflow") is False
                     and len(rows) == terminal.get("ok"))
    verdict = gate.evaluate(data)
    # The 15s timer is checked just before capture starts. The raw capture
    # start-to-start gap is observable but is not the exact poll interval.
    return {
        "version": data["version"], "terminal_status": terminal.get("status"),
        "valid_success_records": len(rows), "invalid_record_indices": invalid,
        "success_record_count_matches": log_integrity,
        "rows": rows, "capture_start_gaps_us": intervals,
        "minimum_capture_start_gap_us": min(intervals, default=None),
        "short_start_gap_review": any(gap < 15_000_000 for gap in intervals),
        "min_us": min(totals, default=None),
        "max_us": max(totals, default=None),
        "mean_us": statistics.mean(totals) if totals else None,
        "original_gate": verdict, "psram_largest_measured": False,
        "exact_poll_spacing_proven": False, "release_go": False,
    }


def main():
    """Produce a new receipt without mutating or contacting the device."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.input.read_bytes()
    result = audit(json.loads(raw))
    result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    logger.info("RECORD_AUDIT={} valid={} terminal={} gate={}",
                "PASS" if result["success_record_count_matches"] else "REVIEW",
                result["valid_success_records"], result["terminal_status"],
                result["original_gate"]["measurement_pass"])
    return 0 if result["success_record_count_matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
