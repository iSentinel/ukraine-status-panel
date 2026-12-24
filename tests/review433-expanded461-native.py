#!/usr/bin/env python3
"""Check expanded .461 QA and reject fabricated graph/release results."""

import argparse
from copy import deepcopy
from pathlib import Path
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import review433_expanded461 as api


def reject(operation):
    """Require malformed evidence to be refused."""
    try:
        operation()
    except ValueError:
        return 1
    raise AssertionError("Invalid expanded evidence accepted")


def test_results(plan, report):
    """Reject incorrect candidate, PASS counts, omitted QR423 and live claims."""
    mutations = (
        ("candidate", "0.115.459-dev"),
        ("release_go", True),
        ("physical_acceptance", True),
        ("full_legacy_regression_pass", True),
        ("ota_attempts", False),
    )
    count = 0
    for key, value in mutations:
        changed = dict(report, **{key: value})
        count += reject(lambda: api.validate_results(plan, changed))
    changed = deepcopy(report)
    changed["results"][-1]["status"] = "PASS"
    changed["results"][-1]["exit_code"] = 0
    count += reject(lambda: api.validate_results(plan, changed))
    changed = deepcopy(report)
    changed["totals"]["lineage"]["pass"] = 17
    count += reject(lambda: api.validate_results(plan, changed))
    changed = dict(report, results=report["results"][:-1])
    count += reject(lambda: api.validate_results(plan, changed))
    return count


def test_graph(graph, replay):
    """Reject incorrect metadata, object recovery or firmware rebuild claims."""
    changes = (
        ("objects", 1628),
        ("edges", 326457),
        ("archive_sha256", "0" * 64),
        ("independent_firmware_rebuild", True),
        ("original_qr423_graph_recovered", True),
        ("object_files_restored", True),
    )
    return sum(reject(lambda: api.validate_graph(
        graph, dict(replay, **{key: value}))) for key, value in changes)


def main():
    """Test immutable on-disk evidence and fourteen negative inputs."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    actual = api.collect_expanded(ROOT)
    assert actual["passed"] == 36 and actual["total"] == 37
    assert actual["groups"]["exact461"]["pass"] == 10
    plan, _ = api.read_json(ROOT, api.RUN / "intent.json")
    report, _ = api.read_json(ROOT, api.RUN / "report.json")
    graph, _ = api.read_json(ROOT, api.GRAPH / "receipt.json")
    replay, _ = api.read_json(ROOT, api.GRAPH / "independent-index-read.json")
    count = test_results(plan, report) + test_graph(graph, replay)
    assert count == 14
    logger.info("EXPANDED461_GATE=PASS negative_cases={} release=NO_GO", count)


if __name__ == "__main__":
    main()
