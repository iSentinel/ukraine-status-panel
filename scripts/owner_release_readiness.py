#!/usr/bin/env python3
"""Report physical release readiness using the configured approval policy.

This tool never changes a checkpoint. Owner mode does not require Ed25519;
the original independent signed readiness check remains available unchanged.
"""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

from loguru import logger

from receipt_v2_owner_review import ROOT, policy, verified_approval

BASE = ROOT / "artifacts/release-reconciliation-20261105-r1/release-readiness.py"


def baseline():
    """Rerun all original physical and source integrity checks read-only."""
    spec = importlib.util.spec_from_file_location("usp_owner_base_readiness", BASE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checks = module.observed_checks()
    if not all(type(value) is bool for value in checks.values()):
        raise ValueError("Original readiness checks are malformed")
    return checks


def owner_verified():
    """Require a separate manual owner declaration with original proof hashes."""
    try:
        result = verified_approval()
    except (ValueError, OSError, KeyError, TypeError):
        return False
    return (
        result["status"] == "OWNER_APPROVAL_VERIFIED_NOT_APPLIED"
        and result["proof_files"] == 24
        and result["independently_signed"] is False
    )


def owner_route_present():
    """Require the reviewed operator route to still be installed."""
    return all(
        (ROOT / name).is_file()
        for name in (
            "scripts/receipt_v2_owner_production.py",
            "scripts/receipt_v2_owner_payload.py",
            "scripts/receipt_v2_accept.py",
        )
    )


def unreadable_baseline(settings, error):
    """Return NO_GO without inventing any missing proof status."""
    checks = {
        "baseline_evidence_available": False,
        "owner_approval_verified": owner_verified(),
        "owner_production_route_present": owner_route_present(),
    }
    return {
        "status": "NO_GO",
        "mode": settings["default_mode"],
        "independently_signed": False,
        "release": settings["supported_release"],
        "accepted_rollback": "0.115.414-dev",
        "checks": checks,
        "blockers": [name for name, ok in checks.items() if not ok],
        "readiness_error": f"{type(error).__name__}: {error}"[:260],
        "may_accept_release": False,
        "release_promoted": False,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def assess():
    """Refuse missing baseline records rather than crashing or guessing."""
    settings = policy()
    try:
        checks = baseline()
        if not isinstance(checks, dict) or not checks:
            raise ValueError("Unusable original readiness checks")
        if not all(type(value) is bool for value in checks.values()):
            raise ValueError("Readiness checks must be Boolean")
        checks.pop("external_signed_review_verified")
    except (ValueError, OSError, KeyError, TypeError) as error:
        return unreadable_baseline(settings, error)
    checks["owner_approval_verified"] = owner_verified()
    checks["owner_production_route_present"] = owner_route_present()
    failures = [name for name, result in checks.items() if not result]
    return {
        "status": "GO" if not failures else "NO_GO",
        "mode": settings["default_mode"],
        "independently_signed": False,
        "release": settings["supported_release"],
        "accepted_rollback": "0.115.414-dev",
        "checks": checks, "blockers": failures,
        "may_accept_release": not failures,
        "release_promoted": False,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def main():
    """Print blockers and optionally save a new, exclusive evidence record."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = assess()
    if args.output:
        with args.output.open("x") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    logger.info("OWNER_RELEASE_READINESS={} blockers={}",
                report["status"], report["blockers"])


if __name__ == "__main__":
    main()
