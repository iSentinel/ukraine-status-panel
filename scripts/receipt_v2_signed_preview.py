#!/usr/bin/env python3
"""Preview a signed V2 release only after authentic, reviewed proof checks.

This tool never accepts firmware or writes production state.
"""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
DRAFT = STAGE / "reconciliation-receipt-draft.json"
AUTHORITY = Path("/etc/ukraine-status-panel/receipt-v2-review-authority.json")
APPROVAL = ROOT / ".work-state/receipt-v2-signed-approval.json"


def load_module(name, path):
    """Load one reviewed local module without executing its command line."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    """Fail closed rather than accepting incomplete review evidence."""
    if not condition:
        raise ValueError(message)


def approved_review(authority_path, approval_path):
    """Verify an independent signature over the exact .415 proof draft."""
    checker = load_module(
        "usp_review_pipeline_signature", ROOT / "scripts/receipt_v2_review.py"
    )
    result = checker.verify(ROOT, authority_path, approval_path, DRAFT)
    require(result["status"] == "SIGNED_REVIEW_VERIFIED_NOT_APPLIED",
            "Signed review did not pass")
    require(result["release_version"] == "0.115.415-dev",
            "Signed approval belongs to another release")
    return result


def verified_source():
    """Require the authentic, current hardware evidence and state pointers."""
    adapter = load_module(
        "usp_review_pipeline_adapter", STAGE / "receipt-v2-adapter.py"
    )
    result = adapter.preview()
    require(result["status"] == "DRYRUN_STRICT_V2_NOT_APPLIED",
            "V2 evidence adapter is not in safe preview mode")
    require(result["proof_files"] == 24 and result["verified_paths"] == 6,
            "Missing verified R3 proof or legacy mapping")
    require(result["accepted_before"] == "0.115.414-dev",
            "Accepted rollback unexpectedly changed")
    return result


def verified_transition(adapter_result):
    """Require all six coordinated file targets, including action history."""
    planner = load_module(
        "usp_review_pipeline_shadow", STAGE / "receipt-v2-transition.py"
    )
    transaction = load_module(
        "usp_review_pipeline_atomic", ROOT / "scripts/receipt_v2_atomic.py"
    )
    result = planner.compute_transition(adapter_result)
    require(result["status"] == "DRYRUN_TRANSACTION_NOT_APPLIED",
            "Transition is not a dry run")
    require(len(transaction.TARGETS) == 6 and
            tuple(result["atomic_file_set"]) == tuple(transaction.TARGETS),
            "Shadow plan and six-file transaction target list disagree")
    require("accepted_version" in result["changed_fields"],
            "Transition lacks an accepted-version pointer")
    try:
        transaction.fixture_guard(ROOT)
    except ValueError:
        pass
    else:
        raise ValueError("Production release writes are unexpectedly enabled")
    return result, transaction.TARGETS


def preview(authority_path=AUTHORITY, approval_path=APPROVAL):
    """Generate an advisory report only after signed and physical proof pass."""
    approval = approved_review(authority_path, approval_path)
    adapter = verified_source()
    transition, targets = verified_transition(adapter)
    return {
        "status": "SIGNED_PREVIEW_ONLY_NOT_APPLIED",
        "installed_version": approval["release_version"],
        "accepted_rollback": adapter["accepted_before"],
        "reviewer_id": approval["reviewer_id"],
        "receipt_sha256": approval["receipt_sha256"],
        "approval_sha256": sha256(Path(approval_path).read_bytes()).hexdigest(),
        "proof_files": adapter["proof_files"],
        "real_r3_mappings": adapter["verified_paths"],
        "would_change_fields": transition["changed_fields"],
        "coordinated_targets": list(targets),
        "production_apply_available": False,
        "firmware_build_or_ota": False,
        "state_or_device_modified": False,
    }


def main():
    """Use only configured production trust; there is no apply switch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Exclusive preview JSON path")
    args = parser.parse_args()
    try:
        report = preview()
    except (KeyError, ValueError, OSError, TypeError) as error:
        logger.error("RECEIPT_V2_SIGNED_PREVIEW=BLOCKED {}", error)
        raise SystemExit(2) from error
    if args.output:
        with args.output.open("x") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
    logger.info("RECEIPT_V2_SIGNED_PREVIEW={} proofs={} apply=false",
                report["status"], report["proof_files"])


if __name__ == "__main__":
    main()

