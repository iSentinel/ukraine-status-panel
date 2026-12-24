#!/usr/bin/env python3
"""Test .471 formal release gate against synthetic tampering and omissions."""

import argparse
from copy import deepcopy
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(ROOT / "scripts/review471-release-gates.py"))


def check():
    """Require fail-closed results without touching any release state."""
    data = MODULE["collect"]()
    evaluate = MODULE["evaluate"]
    baseline = evaluate(data)
    assert baseline["core_preview_pass"]
    assert baseline["status"] == "NO_GO_FORMAL_RELEASE"
    assert len(baseline["formal_blockers"]) >= 6
    controls = (
        ("actual_image_sha", "0" * 64, "image_sha256"),
        ("source_pinned", False, "candidate_source_pin"),
        ("board_status", "FAIL", "board_contract"),
        ("live_state_version", "0.115.470-dev", "live_version"),
    )
    for key, value, blocked in controls:
        modified = deepcopy(data)
        modified[key] = value
        assert not evaluate(modified)["core_preview_checks"][blocked]
        assert evaluate(modified)["status"] == "NO_GO_FORMAL_RELEASE"
    variants = (
        ("manual_acceptance", "FAIL", "owner_six_checks"),
        ("checks", {}, "owner_six_checks"),
    )
    for key, value, blocked in variants:
        modified = deepcopy(data)
        modified["owner"][key] = value
        assert not evaluate(modified)["core_preview_checks"][blocked]
    modified = deepcopy(data)
    modified["historical_counts"]["NOT_RUN_IN_TRACKED_PASSES"] = 1
    assert not evaluate(modified)["core_preview_checks"]["historic_603_accounted"]
    modified = deepcopy(data)
    modified["formal_optical"] = True
    assert "gt911_uart_trace" in evaluate(modified)["formal_blockers"]
    assert evaluate(modified)["status"] == "NO_GO_FORMAL_RELEASE"
    logger.info("RELEASE471_GATES_NATIVE=PASS baseline + 8 negative cases")


def main():
    """Expose a regular -h/--help and noninteractive test entry point."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()


if __name__ == "__main__":
    main()
