#!/usr/bin/env python3
"""Check exact integer precision for future ESPHome float sensor counters."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from loguru import logger


def float32(value):
    """Round a numeric value through the IEEE754 binary32 wire format."""
    binary = struct.pack("<f", float(value))
    return struct.unpack("<f", binary)[0]


def verify_limit():
    """Reject the first silent unit increment loss beyond 2**24."""
    max_exact = 1 << 24
    for number in (0, 1, 2, max_exact - 2, max_exact - 1,
                   max_exact):
        assert float32(number) == number
    assert float32(max_exact + 1) == float32(max_exact)
    assert float32(max_exact + 2) == max_exact + 2
    return max_exact


def main():
    """Print machine-readable source-only evidence, no panel contact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    maximum = verify_limit()
    report = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS_FLOAT32_EXACT_INTEGER_BOUNDARY",
        "max_contiguous_exact_integer": maximum,
        "first_lost_increment": maximum + 1,
        "must_fail_closed_when_exhausted": True,
        "future_only": True,
        "firmware_builds": 0,
        "device_writes": 0,
        "ota_attempts": 0,
    }
    if args.output:
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    logger.info("LCD_PAGE_COUNTER_FLOAT32_GATE=PASS max_exact={}", maximum)


if __name__ == "__main__":
    main()
