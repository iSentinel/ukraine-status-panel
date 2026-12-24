#!/usr/bin/env python3
"""Offline projection of documented Antigravity quota fractions to .466."""

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import runpy
import sys
import time

from loguru import logger


ROOT = Path(__file__).resolve().parent
BASE = runpy.run_path(str(ROOT / "ai-quota466-project.py"))
SENDER = runpy.run_path(str(ROOT / "ai-quota466-send.py"))
require = BASE["require"]


def reset_epoch(value, delta, observed):
    """Use absolute provider reset; a countdown only checks consistency."""
    if value is None:
        require(delta is None, "absolute reset missing")
        return None
    require(isinstance(value, str) and len(value) <= 40, "reset format")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo is not None, "reset timezone")
    epoch = int(dt.timestamp())
    if delta is not None:
        require(type(delta) is int and delta >= 0, "reset countdown")
        require(abs(epoch - observed - delta) <= 120, "reset disagreement")
    return epoch


def project(raw, selected, observed, now):
    """Map only explicitly selected buckets and confirmed window durations."""
    require(isinstance(raw, dict) and raw.get("product") == "antigravity",
            "product")
    buckets = raw.get("quota")
    require(isinstance(buckets, dict) and 1 <= len(selected) <= 2, "quota")
    require(len({r[0] for r in selected}) == len(selected), "slot collision")
    require(len({r[1] for r in selected}) == len(selected), "bucket collision")
    rows = []
    for slot, bucket, duration in selected:
        require(type(slot) is int and slot in (0, 1), "slot")
        require(isinstance(bucket, str) and 0 < len(bucket) <= 128, "bucket")
        item = buckets.get(bucket)
        require(isinstance(item, dict), "missing bucket")
        require(item.get("disabled", False) is False, "disabled bucket")
        fraction = item.get("remaining_fraction")
        require(type(fraction) in (int, float) and math.isfinite(fraction)
                and 0 <= fraction <= 1, "fraction")
        reset = reset_epoch(item.get("reset_time"),
                            item.get("reset_in_seconds"), observed)
        rows.append(BASE["quota_row"](2, slot, 100 * (1 - fraction),
                                      duration, reset, observed, now))
    return SENDER["validate_rows"](rows, now)


def arguments():
    """Require an explicit mapping; never infer periods from bucket labels."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path,
                        help="Read a captured payload; default stdin")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observed-at", type=int, required=True,
                        help="Verified actual quota observation time, not render time")
    parser.add_argument("--bucket", nargs=3, action="append", required=True,
                        metavar=("SLOT", "BUCKET_ID", "WINDOW_MINUTES"))
    return parser.parse_args()


def main():
    """Read bounded data in memory and export only numeric arguments."""
    args = arguments()
    try:
        if args.input:
            with args.input.open("rb") as stream:
                raw = stream.read(131073)
        else:
            raw = sys.stdin.buffer.read(131073)
        require(len(raw) <= 131072, "input size")
        payload = json.loads(raw, object_pairs_hook=SENDER["unique_object"])
        selected = [(int(s), bucket, int(d)) for s, bucket, d in args.bucket]
        rows = project(payload, selected, args.observed_at, int(time.time()))
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(rows, stream, indent=2)
            stream.write("\n")
    except (ValueError, TypeError, OSError, OverflowError):
        logger.error("AI466_ANTIGRAVITY=FAIL; no panel call")
        return 1
    logger.info("AI466_ANTIGRAVITY=PASS windows={} network=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
