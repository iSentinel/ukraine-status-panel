#!/usr/bin/env python3
"""Test distinct release evidence blockers without approving firmware."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load_doctor():
    """Import the local read-only doctor without invoking its CLI."""
    path = ROOT / "scripts/firmware-release-evidence-doctor.py"
    spec = spec_from_file_location("usp_evidence_doctor", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_cases(doctor):
    """Exercise missing candidate, drift, proof loss and owner checks."""
    classify = doctor.classify
    assert classify(True, True, True, True)["status"] == (
        "FURTHER_RELEASE_GATES_REQUIRED")
    assert not classify(True, True, True, True)["may_accept_release"]
    result = classify(False, False, True, True)
    assert result["status"] == "NO_GO"
    assert result["blockers"] == [
        "original_spotify_candidate_manifest_missing",
        "working_source_differs_from_frozen_415",
    ]
    assert "owner_approval_not_verified" not in result["blockers"]
    assert "authentic_24_proofs_not_verified" not in result["blockers"]
    assert "authentic_24_proofs_not_verified" in (
        classify(True, True, False, True)["blockers"])
    assert "owner_approval_not_verified" in (
        classify(True, True, True, False)["blockers"])
    return 4


def main():
    """Run synthetic classifications, not the owner approval workflow."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checked = run_cases(load_doctor())
    logger.info("RELEASE_EVIDENCE_DOCTOR_NATIVE=PASS cases={} "
                "no_release_acceptance=True", checked)


if __name__ == "__main__":
    main()
