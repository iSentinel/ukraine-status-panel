#!/usr/bin/env python3
"""Check that the .459 report fails closed on detached or mixed evidence."""

import argparse
from copy import deepcopy
from pathlib import Path
import runpy

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def reject(operation):
    """Require the proposed invalid result to fail validation."""
    try:
        operation()
    except ValueError:
        return 1
    raise AssertionError("Invalid readiness evidence was accepted")


def gate_inputs(api, state, records):
    """Test stale checkpoint references and mismatched archive evidence."""
    frozen = records["frozen"]
    intent = records["input"]
    graph = dict(records["graph"], version="0.115.443-dev")
    count = reject(lambda: api["verify_graph"](ROOT, graph, frozen, intent))
    graph = deepcopy(records["graph"])
    graph["members"]["src/main.cpp"]["sha256"] = "0" * 64
    count += reject(lambda: api["verify_graph"](ROOT, graph, frozen, intent))
    graph = deepcopy(records["graph"])
    graph["archive"]["sha256"] = "0" * 64
    count += reject(lambda: api["verify_graph"](ROOT, graph, frozen, intent))
    wrong = deepcopy(state)
    key, _, field = api["STATE_KEYS"]["run"]
    wrong[key][field] = "0" * 64
    count += reject(lambda: api["load_records"](ROOT, wrong))
    return count


def gate_outcomes(api, state, records):
    """Reject a mixed firmware epoch or a changed QA disposition."""
    wrong = dict(state, physical_device_version_actual=api["VERSION"])
    count = reject(lambda: api["verify_boundary"](wrong, records))
    data = deepcopy(records)
    data["physical"]["ota_attempts"] = False
    count += reject(lambda: api["verify_boundary"](state, data))

    run = deepcopy(records["run"])
    cases = records["input"]["tests"]
    run["results_after_test_corrections"]["passed"] = 32
    count += reject(lambda: api["verify_run"](run, cases))
    run = deepcopy(records["run"])
    run["qr423_original_found"] = True
    count += reject(lambda: api["verify_run"](run, cases))
    return count


def main():
    """Check live files once, then exercise negative cases in memory."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    api = runpy.run_path(str(ROOT / "scripts/review433_readiness459.py"))
    report = api["collect_459"]()
    assert report["candidate"] == "0.115.459-dev"
    assert report["panel_version_readonly"] == "0.115.441-dev"
    assert report["software"]["one_pass"] == {"passed": 31, "total": 32}
    assert "ORIGINAL_QR423_GRAPH" in report["blockers"]
    assert report["release_go"] is False
    checkpoint = Path(".work-state/firmware-progress.json")
    state, _ = api["read_json"](ROOT, checkpoint)
    records, _ = api["load_records"](ROOT, state)
    count = gate_inputs(api, state, records)
    count += gate_outcomes(api, state, records)
    duplicates = '{"pass":true,"pass":false}'
    count += reject(lambda: api["parse_document"](duplicates))
    count += reject(lambda: api["parse_document"]('{"value":NaN}'))
    assert count == 10
    logger.info("Exact .459 readiness passed, {} inputs rejected", count)


if __name__ == "__main__":
    main()
