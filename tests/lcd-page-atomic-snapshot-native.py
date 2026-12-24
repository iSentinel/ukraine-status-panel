#!/usr/bin/env python3
"""Host-only strict compact diagnostic snapshot contract for future ESP32."""

import argparse
import math
import re

from loguru import logger


PATTERN = re.compile(r"v1:([0-9]|[1-9][0-9]{0,7}):"
                     r"([0-9]|[1-9][0-9]{0,7}):([01])\Z")
MAX_COUNT = 1 << 24
MAX_GENERATION = (1 << 24) - 1


def parse_snapshot(value, age_s, maximum_age=30):
    """Refuse malformed, stale, exhausted or ambiguous paired state."""
    if type(age_s) not in (float, int) or not math.isfinite(age_s):
        raise ValueError("Missing or nonfinite snapshot age")
    if not 0 <= age_s <= maximum_age:
        raise ValueError("Stale snapshot")
    if type(value) is not str or len(value) > 48:
        raise ValueError("Missing or oversized compact snapshot")
    match = PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("Unexpected version or snapshot encoding")
    generation, count = (int(match.group(1)), int(match.group(2)))
    exhausted = match.group(3) == "1"
    if not 0 <= generation < MAX_GENERATION:
        raise ValueError("Generation exhausted or malformed")
    if not 0 <= count <= MAX_COUNT:
        raise ValueError("Count outside exact float32 domain")
    if exhausted or count == MAX_COUNT:
        return {"status": "SATURATED_NO_GO", "valid": False}
    return {"status": "TASK_SNAPSHOT_FORMAT_READY", "valid": True,
            "generation": generation, "count": count,
            "can_prove_physical_flicker_absence": False}


def check_sequence(rows):
    """Detect counter resets and generation-inconsistent updates."""
    previous = None
    for value, age_s in rows:
        item = parse_snapshot(value, age_s)
        if not item["valid"]:
            return {"status": item["status"], "valid": False}
        if previous is not None:
            count, generation = previous
            if item["generation"] < generation or item["count"] < count:
                raise ValueError("Counter or task generation decreased")
            if item["generation"] == generation and item["count"] != count:
                raise ValueError("Count advanced without new generation")
        previous = item["count"], item["generation"]
    return {"status": "SOURCE_ONLY_SEQUENCE_READY",
            "valid": bool(rows), "visual_acceptance": False}


def rejected(callback):
    """Require bad future payloads to be rejected without fallback."""
    try:
        callback()
    except (ValueError,TypeError,OverflowError):
        return
    raise AssertionError("Unsafe snapshot was accepted")


def test_values():
    """Check valid payloads, tampering, stale data and exact limits."""
    assert parse_snapshot("v1:0:0:0", 1)["valid"]
    assert parse_snapshot("v1:21:300:0", 30)["count"] == 300
    assert not parse_snapshot("v1:21:16777216:1", 1)["valid"]
    assert not parse_snapshot("v1:21:16777216:0", 1)["valid"]
    for bad in ("v2:1:2:0","v1:1:2:2","v1:1:2:false",
                "v1:01:2:0","v1:1:02:0","v1:-1:2:0",
                "v1:1:2:0\n","v1:1:2:0 ", "v1:1:2",
                "v1:16777215:1:0","v1:1:16777217:0",
                "v1:999999999:2:0",None,b"v1:1:2:0"):
        rejected(lambda x=bad: parse_snapshot(x, 1))
    for age in (-1,31,float("nan"),float("inf"),None,True):
        rejected(lambda x=age: parse_snapshot("v1:1:2:0",x))
    return 24


def test_sequences():
    """Reject impossible changes while retaining legitimate same-page state."""
    assert check_sequence([("v1:1:0:0",1),("v1:2:2:0",1)])["valid"]
    assert not check_sequence([])["valid"]
    assert not check_sequence([("v1:1:1:0",1)])["visual_acceptance"]
    rejected(lambda: check_sequence([("v1:2:2:0",1),
                                     ("v1:2:3:0",1)]))
    rejected(lambda: check_sequence([("v1:2:2:0",1),
                                     ("v1:3:1:0",1)]))
    rejected(lambda: check_sequence([("v1:2:2:0",1),
                                     ("v1:1:3:0",1)]))
    assert not check_sequence([("v1:1:2:0",1),
                               ("v1:2:16777216:1",1)])["valid"]
    return 7


def main():
    """Run local-only strict Native API snapshot-format specification."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    total = test_values() + test_sequences()
    logger.info("LCD_ATOMIC_SNAPSHOT_FORMAT=PASS cases={} future_only=True",
                total)


if __name__ == "__main__":
    main()
