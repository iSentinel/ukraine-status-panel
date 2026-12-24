#!/usr/bin/env python3
"""Check future-only LCD page count and exhaustion quality policy."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
COUNTER = "LCD Logical Page Transition Total"
FLAG = "LCD Logical Page Counter Exhausted"


def load_model():
    """Import a pure source model without contacting the display."""
    path = ROOT / "tests/lcd-page-counter-quality.py"
    spec = spec_from_file_location("page_counter_quality", path)
    item = module_from_spec(spec)
    spec.loader.exec_module(item)
    return item


def sample(count, exhausted=False, count_age=1, flag_age=1):
    """Generate one synthetic independently timestamped sensor pair."""
    return {"values": {COUNTER: count, FLAG: exhausted},
            "age_s": {COUNTER: count_age, FLAG: flag_age}}


def rejected(action):
    """Demand malformed or missing evidence to fail closed."""
    try:
        action()
    except (ValueError, TypeError, KeyError, OverflowError):
        return
    raise AssertionError("Unsafe page-counter pair accepted")


def verify_limits(model):
    """Test float32 precision, saturation and missing quality flags."""
    assert model.inspect_pair(**sample(3))["status"] == "EXACT_PAIR_READY"
    assert model.inspect_pair(**sample(0))["count"] == 0
    maximum = 1 << 24
    assert model.inspect_pair(**sample(maximum-1))["count"] == maximum-1
    assert model.inspect_pair(**sample(maximum))["status"] == "SATURATED_NO_GO"
    assert model.inspect_pair(**sample(3, True))["status"] == "SATURATED_NO_GO"
    for bad in (maximum+1, maximum*2, 1.5, True, float("nan"),
                float("inf"), -1):
        rejected(lambda x=bad: model.inspect_pair(**sample(x)))
    for bad in (0, "false", None):
        rejected(lambda x=bad: model.inspect_pair(**sample(2, x)))
    for bad in (31, -1, float("nan")):
        rejected(lambda x=bad: model.inspect_pair(**sample(2, flag_age=x)))
    rejected(lambda: model.inspect_pair(**sample(2, count_age=31)))
    rejected(lambda: model.inspect_pair(sample(2)["values"], {}))
    return 18


def verify_sequences(model):
    """Require monotonic unsaturated counters for sampled sequences."""
    assert model.inspect_sequence([sample(0), sample(1)])["valid"]
    assert not model.inspect_sequence([sample(2), sample(1)])["valid"]
    assert not model.inspect_sequence([sample(1), sample(2, True)])["valid"]
    assert model.inspect_sequence([])["valid"] is False
    return 4



def verify_timestamp_skew(model):
    """Reject incoherent read-only entity pairs even when each is fresh."""
    assert model.inspect_pair(**sample(2, count_age=1, flag_age=6))[
        "status"] == "EXACT_PAIR_READY"
    assert model.inspect_pair(**sample(2, count_age=6, flag_age=1))[
        "status"] == "EXACT_PAIR_READY"
    for first, second in ((1, 29), (29, 1), (0, 5.001), (5.001, 0),
                          (10, 17), (30, 24.9)):
        rejected(lambda x=first, y=second:
                 model.inspect_pair(**sample(2, count_age=x, flag_age=y)))
    rejected(lambda: model.inspect_pair(**sample(2, True, 1, 29)))
    for bad in (True, -1, float("nan"), float("inf"), "5"):
        rejected(lambda x=bad: model.inspect_pair(
            **sample(2), maximum_skew=x))
    assert model.inspect_pair(**sample(2, count_age=1, flag_age=7),
                              maximum_skew=6)["status"] == "EXACT_PAIR_READY"
    assert model.inspect_pair(**sample(2, count_age=1, flag_age=1),
                              maximum_skew=0)["status"] == "EXACT_PAIR_READY"
    return 15


def main():
    """Run deterministic tests with no live device or provider contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model=load_model()
    cases=verify_limits(model)+verify_sequences(model)+verify_timestamp_skew(model)
    logger.info("PAGE_COUNTER_PAIR_QUALITY=PASS cases={} no_device=True",cases)


if __name__ == "__main__":
    main()
