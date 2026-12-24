#!/usr/bin/env python3
"""Verify missing release proofs cause NO_GO without fictional approval."""

import argparse
import importlib.util
from pathlib import Path
import sys
from unittest.mock import patch

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SOURCE = ROOT / "scripts/owner_release_readiness.py"
POLICY = {"default_mode": "owner", "supported_release": "0.115.415-dev"}


def module_under_test():
    """Load the real readiness evaluator without calling its CLI."""
    spec = importlib.util.spec_from_file_location("usp_owner_readiness", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_proof(module):
    """Missing or corrupt proof must be a non-promotable NO_GO."""
    with patch.object(module, "policy", return_value=POLICY):
        with patch.object(module, "baseline",
                          side_effect=ValueError("missing candidate-manifest")):
            with patch.object(module, "owner_verified", return_value=False):
                report = module.assess()
    assert report["status"] == "NO_GO"
    assert not report["may_accept_release"]
    assert report["release_promoted"] is False
    assert report["checks"]["baseline_evidence_available"] is False
    assert "baseline_evidence_available" in report["blockers"]
    assert "missing candidate-manifest" in report["readiness_error"]


def test_good_mocked_baseline(module):
    """Original requirements still all matter when records are readable."""
    baseline = {"source_matches_frozen_415": True,
                "external_signed_review_verified": False}
    with patch.object(module, "policy", return_value=POLICY):
        with patch.object(module, "baseline",
                          side_effect=lambda: dict(baseline)):
            with patch.object(module, "owner_verified", return_value=False):
                report = module.assess()
                assert report["status"] == "NO_GO"
                assert "owner_approval_verified" in report["blockers"]
            with patch.object(module, "owner_verified", return_value=True):
                with patch.object(module, "owner_route_present",
                                  return_value=True):
                    report = module.assess()
                    assert report["status"] == "GO"


def main():
    """Run offline tests and confirm real release is presently not accepted."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = module_under_test()
    test_missing_proof(module)
    test_good_mocked_baseline(module)
    real = module.assess()
    assert real["status"] == "NO_GO"
    assert not real["may_accept_release"]
    logger.info("OWNER_READINESS_MISSING_PROOF=PASS actual_no_go")


if __name__ == "__main__":
    main()
