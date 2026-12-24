#!/usr/bin/env python3
"""Reject manipulated QR426 release receipts and unsupported GO claims."""

import argparse
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/qr426-offline-release-gate.py"


def module():
    """Import the real offline gate and keep device connectors unused."""
    spec = spec_from_file_location("qr426_release_gate_negative", SCRIPT)
    loaded = module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def receipts(gate):
    """Read actual local proof before generating in-memory negative cases."""
    qa = gate.QA
    return (
        gate.load_json(qa / "source-only-projection.json"),
        gate.load_json(qa / "compiled-production-source-only.json"),
        gate.load_json(qa / "qr426-production-offline-host488-final-20261114.json"),
        gate.load_json(qa / "api-consumer-impact-matrix.json"),
        gate.load_json(gate.ROOT / ".work-state/firmware-progress.json"),
    )


def cases(gate, received):
    """Produce ten malicious or mistaken evidence substitutions."""
    projection, compiled, final, impact, state = received
    a = deepcopy(projection)
    a["target_version"] = "stale-version"
    yield lambda: gate.verify_profile(a, compiled)
    b = deepcopy(compiled)
    b["production_actions"] = 93
    yield lambda: gate.verify_profile(projection, b)
    c = deepcopy(compiled)
    c["signed"] = True
    yield lambda: gate.verify_build(c, final)
    d = deepcopy(final)
    d["host_regression"]["positions"] = 487
    yield lambda: gate.verify_regression(d)
    e = deepcopy(impact)
    e["source_version"] = "wrong"
    yield lambda: gate.verify_impact(e, projection, state)
    f = deepcopy(impact)
    f["operational_groups"]["history_mutation_or_flush"] = 12
    yield lambda: gate.verify_impact(f, projection, state)
    g = deepcopy(impact)
    g["external_automation_consumers"] = "APPROVED_WITHOUT_PROOF"
    yield lambda: gate.verify_impact(g, projection, state)
    h = deepcopy(state)
    h["recent_physical_identity"]["sha256"] = "0" * 64
    yield lambda: gate.verify_saved_identity(h)
    i = deepcopy(state)
    i["qr426_map_label_cache_20261114"]["physical_optical_fix_verified"] = True
    yield lambda: gate.readiness_blockers(i, impact, final, compiled)
    j = deepcopy(final)
    j["owner_power"] = "GO_UNVERIFIED"
    yield lambda: gate.readiness_blockers(state, impact, j, compiled)


def main():
    """Require every unsafe mutation to fail and missing proof to be NO_GO."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = module()
    receipts_data = receipts(gate)
    rejected = 0
    for candidate in cases(gate, receipts_data):
        try:
            candidate()
        except (ValueError, AssertionError, KeyError, TypeError):
            rejected += 1
        else:
            raise AssertionError("Unsafe release evidence unexpectedly accepted")
    assert rejected == 10
    with patch.object(gate, "QA", gate.ROOT / "not-a-real-proof-directory"):
        missing = gate.assess()
    assert missing["status"] == "NO_GO"
    assert missing["source_integrity"] == "FAIL_CLOSED"
    assert missing["blockers"] == ["source_evidence_invalid"]
    logger.info("QR426_OFFLINE_RELEASE_GATE_NEGATIVE=PASS mutations={} "
                "missing_evidence=NO_GO", rejected)


if __name__ == "__main__":
    main()
