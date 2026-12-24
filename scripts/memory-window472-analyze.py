#!/usr/bin/env python3
"""Inspect bounded .472 diagnostic log records offline, not optical evidence."""

import argparse
from hashlib import sha256
import json
import os
import stat
from typing import Any
from pathlib import Path
import re

from loguru import logger

INPUT_LIMIT = 8 * 1024 * 1024
MARKER = "MEMORY_WINDOW472 "
FIELDS = (
    "admission", "status", "captured", "start_us", "end_us",
    "internal_done", "dma_done", "psram_done", "page_epoch", "page_after",
    "late_before", "late_after", "restart_before", "restart_after",
    "internal_free", "internal_largest", "dma_free", "dma_largest",
    "psram_free", "psram_largest",
)
CLOCKS = {"start_us", "end_us", "internal_done", "dma_done", "psram_done"}


def parse(line: str) -> dict[str, int]:
    """Require every exact field once and unsigned bounded integers."""
    body = line.split(MARKER, 1)[1]
    # Serial log color reset may follow the last field.
    body = re.sub(r"\x1b\[[0-9;]*m$", "", body).strip()
    pairs = body.split()
    if len(pairs) != len(FIELDS):
        raise ValueError("Incomplete diagnostic record")
    result = {}
    for pair, expected in zip(pairs, FIELDS):
        match = re.fullmatch(r"([a-z_]+)=([0-9]{1,20})", pair)
        if not match or match[1] != expected:
            raise ValueError("Invalid diagnostic field")
        value = int(match[2])
        if value >= 2 ** (64 if expected in CLOCKS else 32):
            raise ValueError("Diagnostic integer overflow")
        result[expected] = value
    if result["admission"] not in (0, 1) or result["captured"] not in (0, 1):
        raise ValueError("Invalid admission or capture flag")
    if result["status"] > 7:
        raise ValueError("Unknown diagnostic status")
    return result


def reviewable(row: dict[str, int]) -> None:
    """Do not trust a success enum without checking the numeric record."""
    if row["admission"] != 1 or row["captured"] != 1:
        raise ValueError("Success without admitted capture")
    order = [row[key] for key in ("start_us", "internal_done", "dma_done",
                                 "psram_done", "end_us")]
    if order != sorted(order) or not 60000000 <= order[0] < 240000000:
        raise ValueError("Invalid window chronology")
    if order[-1] - order[0] > 2000:
        raise ValueError("Success exceeds measurement budget")
    for prefix in ("internal", "dma", "psram"):
        if row[prefix + "_largest"] > row[prefix + "_free"]:
            raise ValueError("Invalid same-capability heap bounds")
    if row["page_epoch"] != row["page_after"] or row["page_epoch"] >= 16777215:
        raise ValueError("Invalid page epoch")
    if any(row[key + "_before"] != row[key + "_after"]
           for key in ("late", "restart")):
        raise ValueError("Context changed during success")


def analyze(raw: bytes) -> dict[str, Any]:
    """Preserve missing/failed capture status and never infer visual approval."""
    if len(raw) > INPUT_LIMIT:
        raise ValueError("Log exceeds offline input limit")
    rows = [parse(line) for line in raw.decode("utf-8", errors="strict").splitlines()
            if MARKER in line]
    if len(rows) > 8:
        raise ValueError("Too many attempts for a single boot")
    previous = None
    failed = False
    for row in rows:
        if failed:
            raise ValueError("Attempt after terminal diagnostic failure")
        if row["status"] == 0:
            reviewable(row)
            if previous is not None and row["start_us"] - previous < 15000000:
                raise ValueError("Attempt cadence or boot epoch mismatch")
            previous = row["start_us"]
        else:
            failed = True
    return {
        "status": "NO_RECORDS" if not rows else
        "DIAGNOSTIC_REVIEW_REQUIRED" if failed else "RECORDS_REVIEWABLE",
        "records": rows, "raw_sha256": sha256(raw).hexdigest(),
        "boot_identity_attested": False, "optical_proven": False,
        "target_timing_acceptance": False, "release_go": False,
    }


def read_log(path: Path) -> bytes:
    """Read a bounded regular file and reject changes during the read."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > INPUT_LIMIT:
            raise ValueError("Invalid local log")
        raw = stream.read(INPUT_LIMIT + 1)
        after = os.fstat(stream.fileno())
    if (len(raw) > INPUT_LIMIT or len(raw) != before.st_size
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns):
        raise ValueError("Local log changed")
    return raw


def main() -> int:
    """Read one local log and write an exclusive JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = analyze(read_log(args.input))
    except (OSError, ValueError):
        logger.error("MEMORY472_LOG=INVALID_INPUT")
        return 2
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    logger.info("MEMORY472_LOG={} records={}", result["status"],
                len(result["records"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())