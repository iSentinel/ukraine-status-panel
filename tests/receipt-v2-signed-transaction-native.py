#!/usr/bin/env python3
"""Rehearse real signed six-file release bytes in isolated fixture directories."""

import argparse
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, relative):
    """Load existing receipt modules without invoking command-line actions."""
    source = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(engine, root):
    """Read all six bytes or absence markers for exact rollback comparison."""
    return {
        name: engine.read_file(root / name) for name in engine.TARGETS
    }


def fixture(engine):
    """Copy the actual .415 checkpoint into one disposable release tree."""
    temp = TemporaryDirectory(prefix="usp-receipt-v2-signed-")
    root = Path(temp.name)
    for name in engine.TARGETS:
        source = ROOT / name
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.exists():
            target.write_bytes(source.read_bytes())
    return temp, root, snapshot(engine, root)


def verify_accepted(root):
    """Require internally consistent accepted pointers after a test commit."""
    release = root / "artifacts/0.115.415-region-temperature"
    receipt = json.loads((
        release / "hardware/hardware-accepted-v2-receipt.json"
    ).read_text())
    manifest = json.loads((release / "frozen-manifest.json").read_text())
    state = json.loads((root / ".work-state/firmware-progress.json").read_text())
    owner = json.loads((root / ".work-state/OWNER.json").read_text())
    assert receipt["status"] == "HARDWARE_ACCEPTED_V2"
    assert manifest["validation"] == "hardware_accepted"
    assert manifest["hardware_qualification_receipt"] == (
        "hardware/hardware-accepted-v2-receipt.json"
    )
    assert manifest["version"] == state["accepted_version"] == "0.115.415-dev"
    assert owner["accepted_rollback"] == "0.115.415-dev"
    assert owner["current_stage"] == state["current_stage"] == "415-ACCEPTED-V2"
    assert state["candidate_415"]["build_attempts"] == 1
    assert state["candidate_415"]["ota_attempts"] == 1
    assert "415-ACCEPTED-V2" in (root / ".work-state/CURRENT").read_text()
    assert "415-ACCEPTED-V2" in (root / ".work-state/actions.log").read_text()


def commit_once(engine, after):
    """Verify all six signed bytes, journal and final fixture contents."""
    temp, root, _ = fixture(engine)
    with temp:
        outcome = engine.commit(
            root, after, "signed-complete", postcheck=verify_accepted
        )
        assert outcome == "COMMITTED"
        assert snapshot(engine, root) == after
        engine.require_clean_transactions(root)
    return 1


def partial_faults(engine, after):
    """Rollback each ordinary failure after one of six file replacements."""
    for index in range(1, len(engine.TARGETS) + 1):
        temp, root, original = fixture(engine)
        with temp:
            try:
                engine.commit(root, after, "fault", fail_after=index)
            except OSError:
                pass
            else:
                raise AssertionError(f"Fault {index} was not raised")
            assert snapshot(engine, root) == original
            engine.require_clean_transactions(root)
    return len(engine.TARGETS)


def interruptions(engine, after):
    """Recover complete original bytes after six abrupt interruption points."""
    for index in range(1, len(engine.TARGETS) + 1):
        temp, root, original = fixture(engine)
        with temp:
            try:
                engine.commit(root, after, "crash", crash_after=index)
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError(f"Crash {index} was not raised")
            assert engine.recover(root, "crash") == "RECOVERED"
            assert snapshot(engine, root) == original
            engine.require_clean_transactions(root)
    return len(engine.TARGETS)


def main():
    """Use only throwaway signatures and fixture writes, never production."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    engine = load("usp_signed_fixture_atomic", "scripts/receipt_v2_atomic.py")
    payload = load("usp_signed_fixture_payload",
                   "scripts/receipt_v2_payload_preview.py")
    verifier = load("usp_signed_fixture_review", "scripts/receipt_v2_review.py")
    helper = load("usp_signed_fixture_key", "tests/receipt-v2-review-native.py")
    before = snapshot(engine, ROOT)
    with TemporaryDirectory(prefix="usp-review-fixture-") as folder:
        authority, approval, _ = helper.fixture(Path(folder), verifier)
        signed, after = payload.build_signed_payload(authority, approval)
        assert signed["status"] == "SIGNED_PREVIEW_ONLY_NOT_APPLIED"
        completed = commit_once(engine, after)
        faults = partial_faults(engine, after)
        crashes = interruptions(engine, after)
    assert snapshot(engine, ROOT) == before
    logger.info("RECEIPT_V2_SIGNED_FULL_TRANSACTION=PASS commit={} "
                "rollbacks={} crash_recoveries={} production_writes=0",
                completed, faults, crashes)


if __name__ == "__main__":
    main()

