#!/usr/bin/env python3
"""Reject mixed or fabricated .461 release readiness records."""

import argparse
from copy import deepcopy
import importlib
import sys
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
api = importlib.import_module("review433_readiness461")


def reject(operation):
    """Require a proposed invalid result to fail closed."""
    try:
        operation()
    except ValueError:
        return 1
    raise AssertionError("Bad .461 readiness evidence accepted")


def invalid_inputs(frozen, run, state):
    """Check firmware epoch, parent, exact image and false approvals."""
    cases = (
        ("candidate", "0.115.459-dev"),
        ("frozen_manifest_sha256", "0" * 64),
        ("targeted_pass", 9),
        ("full_461_regression_pass", True),
        ("qr423_original_graph_recovered", True),
        ("ct_calibration_proven", True),
        ("physical_lcd_gt911_sht45_accepted", True),
        ("owner_approval_exact461_ota", True),
        ("release_go", True),
        ("ota_attempts", False),
        ("device_writes", 1),
        ("installed_version", "0.115.461-dev"),
    )
    count = 0
    for key, value in cases:
        altered = dict(run, **{key: value})
        count += reject(lambda: api.validate(frozen, altered, state))
    altered = deepcopy(frozen)
    altered["images"]["firmware.ota.bin"]["sha256"] = "0" * 64
    count += reject(lambda: api.validate(altered, run, state))
    altered = dict(state, physical_device_version_actual="0.115.461-dev")
    count += reject(lambda: api.validate(frozen, run, altered))
    return count


def invalid_file_pin(frozen, run):
    """An ordinary file with the wrong claimed SHA must fail the report."""
    mutated = deepcopy(frozen)
    name = next(iter(mutated["new_source_pins"]))
    mutated["new_source_pins"][name] = "0" * 64
    return reject(lambda: api.verify_files(ROOT, mutated, run))


def main():
    """Check stored evidence and reject all in-memory mutations."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    report = api.collect_461()
    assert report["software"]["targeted"] == {"passed": 8, "total": 8}
    assert report["candidate"] == "0.115.461-dev"
    assert report["panel_version_readonly"] == "0.115.441-dev"
    assert report["release_go"] is False and len(report["blockers"]) == 9
    frozen, _ = api.read_json(ROOT, api.FROZEN / "build-evidence.json")
    run, _ = api.read_json(ROOT, api.RUN)
    state, _ = api.read_json(ROOT, Path(".work-state/firmware-progress.json"))
    total = invalid_inputs(frozen, run, state) + invalid_file_pin(frozen, run)
    assert total == 15
    logger.info("READINESS461=PASS negative_cases={} release=NO_GO", total)


if __name__ == "__main__":
    main()
