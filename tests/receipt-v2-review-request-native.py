#!/usr/bin/env python3
"""Verify the unsigned review request matches all genuine .415 evidence."""

import argparse
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
DRAFT = STAGE / "reconciliation-receipt-draft.json"


def module():
    """Load the real request maker without writing another request."""
    source = ROOT / "scripts/receipt_v2_review_request.py"
    spec = importlib.util.spec_from_file_location("usp_request_test", source)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def reject(call):
    """Require refusal of changed or insufficient release evidence."""
    try:
        call()
    except (ValueError, OSError, KeyError):
        return
    raise AssertionError("Invalid review request passed authenticity checks")


def modified_drafts(tool):
    """Reject missing files, altered hashes and changed release versions."""
    genuine = json.loads(DRAFT.read_text())
    corruptions = [
        dict(genuine, release_version="0.115.416-dev"),
        dict(genuine, proof_sha256=dict(list(
            genuine["proof_sha256"].items()
        )[:-1])),
    ]
    changed = deepcopy(genuine)
    first = next(iter(changed["proof_sha256"]))
    changed["proof_sha256"][first] = "0" * 64
    corruptions.append(changed)
    with TemporaryDirectory(prefix="usp-request-fault-") as name:
        alternate = Path(name) / "draft.json"
        for item in corruptions:
            alternate.write_text(json.dumps(item) + "\n")
            with patch.object(tool, "DRAFT", alternate):
                reject(tool.verified_inputs)
    return len(corruptions)


def wrong_adapter(tool):
    """Reject an adapter that skipped authentic R3 qualification."""
    real_load = tool.load
    def altered(name, path):
        result = real_load(name, path)
        if path.name == "receipt-v2-adapter.py":
            result.preview = lambda: {"status": "UNVERIFIED"}
        return result
    with patch.object(tool, "load", side_effect=altered):
        reject(tool.verified_inputs)
    return 1


def main():
    """Assert the request is complete, unsigned and non-mutating."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = module()
    originals = (
        ROOT / ".work-state/firmware-progress.json",
        ROOT / "artifacts/0.115.415-region-temperature/frozen-manifest.json",
        DRAFT,
    )
    before = [item.read_bytes() for item in originals]
    proof, receipt, digest = tool.verified_inputs()
    text = tool.render(proof, receipt, digest)
    saved = (STAGE / "independent-review-request.md").read_text()
    assert saved == text
    assert sha256(DRAFT.read_bytes()).hexdigest() == digest
    assert len(receipt["proof_sha256"]) == 24
    assert all(key in text and value in text
               for key, value in receipt["proof_sha256"].items())
    assert tool.unsigned_template(digest)["decision"] == (
        "PENDING_INDEPENDENT_REVIEW"
    )
    denied = modified_drafts(tool) + wrong_adapter(tool)
    assert before == [item.read_bytes() for item in originals]
    logger.info("RECEIPT_V2_REVIEW_REQUEST_NATIVE=PASS proof_files=24 "
                "rejected={} production_unchanged=true", denied)


if __name__ == "__main__":
    main()

