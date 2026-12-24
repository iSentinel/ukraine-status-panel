#!/usr/bin/env python3
"""Prepare an independent .415 receipt review request without approving it."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
RELEASE = ROOT / "artifacts/0.115.415-region-temperature"
DRAFT = STAGE / "reconciliation-receipt-draft.json"
VERSION = "0.115.415-dev"


def load(name, path):
    """Load a local evidence verifier without running its command line."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(ok, message):
    """Reject missing or changed evidence rather than asking to sign it."""
    if not ok:
        raise ValueError(message)


def verified_inputs():
    """Verify the original 24 R3 proof files before preparing review text."""
    adapter = load("usp_request_adapter", STAGE / "receipt-v2-adapter.py")
    preseal = load("usp_request_preseal", STAGE / "verify-readonly-release.py")
    status = adapter.preview()
    draft_bytes = DRAFT.read_bytes()
    draft = json.loads(draft_bytes)
    require(status["status"] == "DRYRUN_STRICT_V2_NOT_APPLIED",
            "Receipt adapter did not verify original R3 evidence")
    require(draft["release_version"] == VERSION and
            len(draft["proof_sha256"]) == 24, "Unexpected receipt evidence")
    for name, value in draft["proof_sha256"].items():
        actual = preseal.digest(preseal.source_file(RELEASE, name))
        require(actual == value, f"Changed evidence: {name}")
    return status, draft, sha256(draft_bytes).hexdigest()


def unsigned_template(receipt_hash):
    """Describe required signable fields without granting a review decision."""
    return {
        "schema": "usp-receipt-v2-approval-ed25519-v1",
        "release_version": VERSION,
        "decision": "PENDING_INDEPENDENT_REVIEW",
        "receipt_sha256": receipt_hash,
        "reviewer_id": None,
        "reviewed_at_utc": None,
        "signature_b64": None,
    }


def introduction(proof, draft, digest):
    """Explain the exact release and its prior hardware evidence."""
    return [
        "# Independent V2 release review — Ukraine Status Panel",
        "",
        "This is a review request, not a signed approval or acceptance.",
        "",
        f"- Installed firmware: {VERSION}",
        f"- Accepted rollback: {proof['accepted_before']}",
        f"- Original receipt SHA256: {digest}",
        f"- Receipt status: {draft['status']}",
        f"- Verified original evidence files: {len(draft['proof_sha256'])}",
        f"- Reviewed R3 proof mappings: {proof['verified_paths']}",
        "- Build1 and OTA1 were each consumed once: do not repeat",
        "- UART: 15.67 minutes with a documented 67-second recorder gap",
        "- Human Odesa Temperature layout confirmation is recorded",
        "- Historical R1/R2 machine failures remain preserved",
        "",
        "## Evidence file SHA256 values",
        "",
    ]


def review_notes(digest):
    """Explain who must approve and how untrusted templates are treated."""
    return [
        "",
        "## Independent reviewer responsibilities",
        "",
        "Verify actual device identity, release history, complete proof hashes",
        "and the accepted rollback before making a decision.",
        "The Ed25519 public key must be trusted through a separate review.",
        "Never trust a public key solely because it accompanies a signature.",
        "The reviewer must provide a genuine decision, identity and UTC time.",
        "",
        "## Unsigned template — cannot pass validation",
        "",
        "~~~json",
        json.dumps(unsigned_template(digest), indent=2),
        "~~~",
        "",
        "An actual approval decision must be APPROVE_RECEIPT_V2_PROMOTION",
        "with a valid signature over the canonical payload. This project",
        "does not create a trusted key, signer identity or private signature.",
        "Production acceptance also needs the separate crash-safe six-file",
        "transaction and a passing post-commit progress audit.",
        "",
    ]


def render(proof, draft, digest):
    """Compose a complete, verifiable Markdown review request."""
    lines = introduction(proof, draft, digest)
    for name, value in sorted(draft["proof_sha256"].items()):
        lines.append(f"- {name} — {value}")
    return "\n".join(lines + review_notes(digest))


def main():
    """Print the immutable receipt digest and optionally write a new request."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New Markdown request file")
    args = parser.parse_args()
    proof, draft, digest = verified_inputs()
    if args.output:
        with args.output.open("x") as stream:
            stream.write(render(proof, draft, digest))
    logger.info("RECEIPT_V2_REVIEW_REQUEST=PASS proofs=24 approved=false "
                "receipt_sha256={}", digest)


if __name__ == "__main__":
    main()

