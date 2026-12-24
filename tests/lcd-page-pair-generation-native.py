#!/usr/bin/env python3
"""Offline design check for a future coherent LCD diagnostic generation."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


COUNT = "LCD Logical Page Transition Total"
FLAG = "LCD Logical Page Counter Exhausted"
MAX_GENERATION = (1 << 24) - 1


def quality():
    """Load the existing host-only paired timestamp-quality gate."""
    source = Path(__file__).resolve().parents[1] / (
        "tests/lcd-page-counter-quality.py"
    )
    spec = spec_from_file_location("lcd_page_quality", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require_generation(counter_gen, exhausted_gen):
    """Refuse unrelated count and exhausted observations."""
    for value in (counter_gen, exhausted_gen):
        if type(value) is not int or not 0 <= value < MAX_GENERATION:
            raise ValueError("Invalid or missing diagnostic generation")
    if counter_gen != exhausted_gen:
        raise ValueError("Cross-generation diagnostic pair")


def check_pair(model, count, exhausted, generations, ages):
    """Enforce both freshness and a common authenticated task epoch."""
    values = {COUNT: count, FLAG: exhausted}
    status = model.inspect_pair(values, {COUNT: ages[0], FLAG: ages[1]})
    require_generation(*generations)
    if status["status"] != "EXACT_PAIR_READY":
        return {"status": status["status"], "valid": False}
    return {"status": "COHERENT_TASK_SNAPSHOT_ONLY", "valid": True,
            "flicker_absence_proven": False}


def check_series(model, rows):
    """Reject mixed epochs, resets and impossible same-epoch changes."""
    previous = None
    for count, exhausted, epoch_count, epoch_flag in rows:
        result = check_pair(model, count, exhausted,
                            (epoch_count, epoch_flag), (1, 1))
        if not result["valid"]:
            raise ValueError("Saturated diagnostic snapshot")
        if previous is not None:
            old_count, old_epoch = previous
            if epoch_count < old_epoch or count < old_count:
                raise ValueError("Counter or generation reset")
            if epoch_count == old_epoch and count != old_count:
                raise ValueError("Changed counter in unchanged generation")
        previous = (count, epoch_count)
    return {"status": "TASK_GENERATIONS_COHERENT_NOT_RGB_PROOF",
            "valid": bool(rows), "visual_acceptance": False}


def rejected(callback):
    """Assert a malformed or asynchronous pair cannot be accepted."""
    try:
        callback()
    except (ValueError, TypeError, KeyError):
        return
    raise AssertionError("Incoherent pair unexpectedly accepted")


def cases(model):
    """Demonstrate timestamp skew is necessary but not sufficient."""
    good = lambda pair, times=(1, 1): check_pair(
        model, 10, False, pair, times)
    assert good((10, 10))["valid"]
    assert good((10, 10))["flicker_absence_proven"] is False
    for pair in ((10, 11), (11, 10), (None, 10), (10, None),
                 (True, 10), (-1, 10), (10.0, 10),
                 ((1 << 24), 10), (10, (1 << 24)),
                 (MAX_GENERATION, MAX_GENERATION)):
        rejected(lambda x=pair: good(x))
    rejected(lambda: good((10, 10), (1, 29)))
    assert good((10, 10), (1, 5))["valid"]
    saturated = check_pair(model, 1 << 24, True, (11, 11), (1, 1))
    assert saturated["status"] == "SATURATED_NO_GO"
    return 15


def sequence_cases(model):
    """Model valid progress and reject mixed-epoch or reset history."""
    valid = [(0, False, 3, 3), (2, False, 4, 4),
             (2, False, 4, 4), (3, False, 5, 5)]
    assert check_series(model, valid)["valid"]
    assert check_series(model, [])["valid"] is False
    assert not check_series(model, valid)["visual_acceptance"]
    rejected(lambda: check_series(model, [(2, False, 2, 2),
                                           (3, False, 2, 2)]))
    rejected(lambda: check_series(model, [(3, False, 4, 4),
                                           (2, False, 5, 5)]))
    rejected(lambda: check_series(model, [(3, False, 4, 4),
                                           (4, False, 3, 3)]))
    rejected(lambda: check_series(model, [(3, False, 4, 4),
                                           (4, False, 5, 6)]))
    rejected(lambda: check_series(model, [(1 << 24, True, 2, 2)]))
    return 8


def main():
    """Run deterministic offline model without touching real hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model = quality()
    count = cases(model) + sequence_cases(model)
    logger.info("PAGE_PAIR_GENERATION_MODEL=PASS cases={} future_only=True", count)


if __name__ == "__main__":
    main()
