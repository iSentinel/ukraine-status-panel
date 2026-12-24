#!/usr/bin/env python3
"""Rehearse a real-shaped .415 V2 checkpoint on disposable copied files."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
STAGE = ROOT / "artifacts/release-reconciliation-20261105-r1"
STAMP = "2026-11-05T14:10:00+02:00"


def load(name, path):
    """Load the engine and shadow planner without running their CLIs."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def modules():
    """Keep the existing writer-based checkpoint calculation unchanged."""
    engine = load("usp_v2_atomic_e2e", ROOT / "scripts/receipt_v2_atomic.py")
    planner = load("usp_v2_shadow_e2e", STAGE / "receipt-v2-transition.py")
    legacy = load("usp_v2_legacy_e2e", STAGE / "preview-checkpoint-v2.py")
    return engine, planner, legacy


def as_bytes(document):
    """Encode one stable, human-readable JSON checkpoint."""
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()


def proposed(planner, legacy):
    """Build an in-memory accepted fixture, never a production receipt."""
    state = json.loads((ROOT / ".work-state/firmware-progress.json").read_text())
    owner = json.loads((ROOT / ".work-state/OWNER.json").read_text())
    manifest = legacy.hypothetical_manifest("0.115.415-dev")
    manifest["accepted_at"] = STAMP
    manifest["hardware_qualification_receipt"] = (
        "hardware/hardware-accepted-v2-receipt.json"
    )
    planned = planner.shadow_candidate(state, manifest)
    planned["updated_at"] = STAMP
    owner.update(accepted_rollback="0.115.415-dev",
                 current_stage=planned["current_stage"],
                 stage=planned["current_stage"],
                 note=planned["current_task"], recorded_at=STAMP)
    fixture_receipt = {
        "schema": "TEST_FIXTURE_ONLY_NOT_A_REAL_ACCEPTED_RECEIPT",
        "version": "0.115.415-dev",
        "status": "FAKE_ACCEPTANCE_FOR_TEST_ONLY",
    }
    return planned, owner, manifest, fixture_receipt


def current_text(state, old):
    """Mirror the existing CURRENT format for a test-only checkpoint."""
    commit = next((line.split("=", 1)[1] for line in old.splitlines()
                   if line.startswith("commit=")), "unknown")
    return (
        f"timestamp={STAMP}\nstage={state['current_stage']}\n"
        f"status={state['current_task_status']}\ncommit={commit}\n"
        f"message={state['current_task']}\n"
    ).encode()


def desired(engine, planner, legacy):
    """Calculate all six proposed files from real read-only project data."""
    state, owner, manifest, receipt = proposed(planner, legacy)
    previous = (ROOT / ".work-state/CURRENT").read_text()
    action_line = (
        f"{STAMP} | {state['current_task_status']} | "
        f"{state['current_stage']} | commit=399bf97 | "
        f"{state['current_task']}\n"
    ).encode()
    return dict(zip(engine.TARGETS, (
        as_bytes(receipt), as_bytes(manifest), as_bytes(state),
        current_text(state, previous), as_bytes(owner),
        (ROOT / ".work-state/actions.log").read_bytes() + action_line,
    )))


def copy_fixture(engine):
    """Copy actual pre-acceptance files, omitting only the new receipt."""
    temp = TemporaryDirectory(prefix="usp-receipt-v2-e2e-")
    root = Path(temp.name)
    originals = {}
    for name in engine.TARGETS:
        source = ROOT / name
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        original = None if name.endswith("accepted-v2-receipt.json") else source.read_bytes()
        if original is not None:
            target.write_bytes(original)
        originals[name] = original
    return temp, root, originals


def snapshot(engine, root):
    """Capture the complete six-file group for equality comparisons."""
    return {name: engine.read_file(root / name) for name in engine.TARGETS}


def consistent(root):
    """Validate the real-shaped checkpoint, owner, manifest and action line."""
    state = json.loads((root / ".work-state/firmware-progress.json").read_text())
    owner = json.loads((root / ".work-state/OWNER.json").read_text())
    manifest = json.loads((root / "artifacts/0.115.415-region-temperature/"
                           "frozen-manifest.json").read_text())
    assert state["accepted_version"] == manifest["version"] == "0.115.415-dev"
    assert owner["accepted_rollback"] == state["accepted_version"]
    assert owner["current_stage"] == state["current_stage"]
    assert state["current_operation"]["status"] == "PASS"
    assert state["candidate_415"]["build_attempts"] == 1
    assert state["candidate_415"]["ota_attempts"] == 1
    assert "machine-r3-readonly/production.json" in state["device_version_evidence"]
    assert state["current_task_status"] in (
        root / ".work-state/CURRENT"
    ).read_text()
    assert state["current_task"] in (
        root / ".work-state/actions.log"
    ).read_text()


def run_normal(engine, after):
    """Commit all six files and confirm the final accepted fixture model."""
    temp, root, before = copy_fixture(engine)
    with temp:
        assert engine.commit(root, after, "integration", postcheck=consistent) == "COMMITTED"
        assert snapshot(engine, root) == after
        assert engine.commit(root, after, "again") == "NO_CHANGE"
    return 1


def run_rollbacks(engine, after):
    """Fail each write and preserve byte-identical copied release data."""
    for index in range(1, len(engine.TARGETS) + 1):
        temp, root, before = copy_fixture(engine)
        with temp:
            try:
                engine.commit(root, after, "rollback", fail_after=index)
            except OSError:
                pass
            else:
                raise AssertionError(f"Rollback not triggered: {index}")
            assert snapshot(engine, root) == before
    return len(engine.TARGETS)


def run_crashes(engine, after):
    """Recover snapshots after abrupt stops before journal updates."""
    for index in range(1, len(engine.TARGETS) + 1):
        temp, root, before = copy_fixture(engine)
        with temp:
            try:
                engine.commit(root, after, "crash", crash_after=index)
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError(f"Crash not triggered: {index}")
            assert engine.recover(root, "crash") == "RECOVERED"
            assert snapshot(engine, root) == before
    return len(engine.TARGETS)


def main():
    """Run an end-to-end fixture with actual .415 source pointers."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    engine, planner, legacy = modules()
    files = tuple(ROOT / name for name in engine.TARGETS[1:])
    before = tuple(sha256(file.read_bytes()).hexdigest() for file in files)
    after = desired(engine, planner, legacy)
    normal = run_normal(engine, after)
    rollbacks = run_rollbacks(engine, after)
    crashes = run_crashes(engine, after)
    assert before == tuple(sha256(file.read_bytes()).hexdigest() for file in files)
    logger.info("RECEIPT_V2_REAL_SHAPE_E2E=PASS normal={} rollback={} "
                "crash={} protected_source_bytes_unchanged=true",
                normal, rollbacks, crashes)


if __name__ == "__main__":
    main()

