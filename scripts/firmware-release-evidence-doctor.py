#!/usr/bin/env python3
"""Diagnose .415 release evidence without accepting, building, or flashing."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "artifacts/spotify-next-candidate-preflight-20261105-r1"
FROZEN = ROOT / "artifacts/0.115.415-region-temperature/frozen-manifest.json"


def read_only_command(arguments):
    """Run one known local read-only inspector with a bounded timeout."""
    result = subprocess.run(
        arguments, cwd=ROOT, capture_output=True,
        text=True, check=False, timeout=50)
    return result.returncode, result.stdout + result.stderr


def original_24_proofs():
    """Check the original proof chain, never reconstruct proof records."""
    args = [
        sys.executable, "-B",
        str(ROOT / "artifacts/release-reconciliation-20261105-r1/"
            "receipt-v2-adapter.py")]
    status, output = read_only_command(args)
    return status == 0 and (
        "DRYRUN_STRICT_V2_NOT_APPLIED proofs=24" in output)


def owner_approval():
    """Verify the original owner record without promoting a release."""
    args = [sys.executable, "-B",
            str(ROOT / "scripts/receipt_v2_owner_review.py")]
    status, output = read_only_command(args)
    return status == 0 and "OWNER_APPROVAL_VERIFIED_NOT_APPLIED" in output


def source_fingerprint():
    """Compare frozen .415 identity with current source, without building."""
    frozen = json.loads(FROZEN.read_text())
    expected = frozen["source_fingerprint"]
    status, output = read_only_command([
        str(ROOT / "scripts/compile-production.sh"), "--fingerprint"])
    lines = [line.strip() for line in output.splitlines()]
    actual = next((line for line in lines if len(line) == 64
                   and all(ch in "0123456789abcdef" for ch in line)), "")
    return {"expected": expected, "actual": actual,
            "matches": status == 0 and actual == expected}


def classify(candidate, fingerprint, proofs, owner):
    """Report specific blockers; no subset makes a release accepted."""
    blockers = []
    if not candidate:
        blockers.append("original_spotify_candidate_manifest_missing")
    if not fingerprint:
        blockers.append("working_source_differs_from_frozen_415")
    if not proofs:
        blockers.append("authentic_24_proofs_not_verified")
    if not owner:
        blockers.append("owner_approval_not_verified")
    return {
        "status": "NO_GO" if blockers else "FURTHER_RELEASE_GATES_REQUIRED",
        "blockers": blockers, "may_accept_release": False,
    }


def assess():
    """Collect only verifiable read-only records and source identity."""
    candidate = BASELINE / "candidate-manifest.json"
    has_candidate = candidate.is_file() and not candidate.is_symlink()
    fingerprint = source_fingerprint()
    proofs = original_24_proofs()
    owner = owner_approval()
    report = classify(has_candidate, fingerprint["matches"], proofs, owner)
    report.update({
        "release": "0.115.415-dev",
        "accepted_rollback": "0.115.414-dev",
        "candidate_manifest_found": has_candidate,
        "authentic_24_proofs_verified": proofs,
        "owner_approval_verified_not_applied": owner,
        "source_fingerprint_matches_frozen": fingerprint["matches"],
        "frozen_source_sha256": fingerprint["expected"],
        "working_source_sha256": fingerprint["actual"],
        "firmware_builds": 0, "ota_attempts": 0, "device_writes": 0,
    })
    return report


def main():
    """Emit a safe summary and optionally a new exclusive JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New exclusive JSON report")
    args = parser.parse_args()
    report = assess()
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2, ensure_ascii=False)
            output.write("\n")
    logger.info("RELEASE_EVIDENCE_DOCTOR={} blockers={} proofs24={} owner={}",
                report["status"], report["blockers"],
                report["authentic_24_proofs_verified"],
                report["owner_approval_verified_not_applied"])


if __name__ == "__main__":
    main()
