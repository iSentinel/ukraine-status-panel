#!/usr/bin/env python3
"""Offline test of QA-build disk guard without a real build or deletion."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


def module():
    """Load the read-only guard as an isolated Python module."""
    source = Path(__file__).with_name("shelly-qa-build-space-guard.py")
    spec = spec_from_file_location("shelly_qa_disk", source)
    value = module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def main():
    """Check both thresholds, boundary values and invalid disk totals."""
    guard = module()
    gib = 1024 ** 3
    allowed = guard.decide(8 * gib, 48 * gib, 5.0, 10.0)
    assert allowed["status"] == "GO" and allowed["allowed"]
    assert not guard.decide(3 * gib, 48 * gib, 5.0, 10.0)["allowed"]
    assert not guard.decide(6 * gib, 100 * gib, 5.0, 10.0)["allowed"]
    boundary = guard.decide(5 * gib, 40 * gib, 5.0, 10.0)
    assert boundary["allowed"] and not boundary["delete_performed"]
    for total, free in ((0, 0), (10, -1), (10, 11)):
        try:
            guard.decide(free, total, 5.0, 10.0)
        except ValueError:
            continue
        raise AssertionError("Invalid usage was accepted")
    logger.info("SHELLY_QA_BUILD_SPACE_GUARD_NATIVE=PASS cases=7")


if __name__ == "__main__":
    main()
