#!/usr/bin/env python3
"""Fail-closed quality policy for future logical LCD page counters."""

import argparse
import math
import struct

from loguru import logger


MAX_EXACT = 1 << 24


def check_age(ages, name, maximum):
    """Require an independent fresh timestamp for each paired entity."""
    age = ages.get(name)
    if type(age) not in (int, float) or not math.isfinite(age):
        raise ValueError("Missing or nonfinite age for " + name)
    if not 0 <= age <= maximum:
        raise ValueError("Missing or stale entity: " + name)


def check_pair_skew(ages, first, second, maximum_skew):
    """Reject independently fresh but temporally incompatible sensors."""
    if (type(maximum_skew) not in (int, float)
            or not math.isfinite(maximum_skew) or maximum_skew < 0):
        raise ValueError("Invalid maximum paired timestamp skew")
    if abs(ages[first] - ages[second]) > maximum_skew:
        raise ValueError("Paired sensor timestamp skew exceeds limit")


def binary32(number):
    """Model the ESPHome numeric-sensor wire representation."""
    return struct.unpack("<f", struct.pack("<f", float(number)))[0]


def inspect_pair(values, age_s, maximum_age=30, maximum_skew=5):
    """Never accept a count without a fresh false exhaustion flag."""
    counter_name = "LCD Logical Page Transition Total"
    quality_name = "LCD Logical Page Counter Exhausted"
    if type(values) is not dict or type(age_s) is not dict:
        raise ValueError("Missing values or timestamps")
    check_age(age_s, counter_name, maximum_age)
    check_age(age_s, quality_name, maximum_age)
    check_pair_skew(age_s, counter_name, quality_name, maximum_skew)
    count = values.get(counter_name)
    exhausted = values.get(quality_name)
    if type(exhausted) is not bool:
        raise ValueError("Exhaustion flag must be a real boolean")
    if type(count) not in (int, float) or not math.isfinite(count):
        raise ValueError("Count must be a finite numeric sensor")
    if not 0 <= count <= MAX_EXACT or int(count) != count:
        raise ValueError("Count exceeds exact integer domain")
    if binary32(count) != count:
        raise ValueError("Count is not exactly representable in float32")
    if exhausted or count == MAX_EXACT:
        return {"status": "SATURATED_NO_GO", "count": int(count),
                "can_prove_no_switch": False}
    return {"status": "EXACT_PAIR_READY", "count": int(count),
            "can_prove_no_switch": False}


def inspect_sequence(rows):
    """Reject resets and ambiguous cross-sample exhaustion."""
    previous = None
    for row in rows:
        result = inspect_pair(row["values"], row["age_s"])
        if result["status"] != "EXACT_PAIR_READY":
            return {"status": result["status"], "valid": False}
        if previous is not None and result["count"] < previous:
            return {"status": "COUNTER_RESET_NO_GO", "valid": False}
        previous = result["count"]
    return {"status": "SEQUENCE_READY_NOT_VISUAL_PROOF",
            "valid": bool(rows), "visual_acceptance": False}


def main():
    """Expose usage and a safe static readiness marker."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logger.info("PAGE_COUNTER_QUALITY_SOURCE=READY future_only=True")


if __name__ == "__main__":
    main()
