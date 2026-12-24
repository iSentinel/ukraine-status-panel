#!/usr/bin/env python3
"""Exercise the receipt-v2 transaction engine without production writes."""

import argparse
from contextlib import contextmanager
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
ENGINE = ROOT / "scripts/receipt_v2_atomic.py"


def load_engine():
    """Import the transaction engine without invoking its command line."""
    spec = importlib.util.spec_from_file_location("usp_receipt_atomic", ENGINE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def example(module):
    """Create a temporary fake release with all five expected paths."""
    with TemporaryDirectory(prefix="usp-receipt-v2-") as name:
        root = Path(name)
        before, after = {}, {}
        for index, relative in enumerate(module.TARGETS):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            old = None if index == 0 else f"OLD-{index}".encode()
            if old is not None:
                path.write_bytes(old)
            before[relative] = old
            after[relative] = f"NEW-{index}".encode()
        yield root, before, after


def snapshot(module, root):
    """Read every target to confirm the entire group, not one file."""
    return {name: module.read_file(root / name) for name in module.TARGETS}


def reject(callback, expected=(ValueError,)):
    """Count a safety refusal only when it actually raises an error."""
    try:
        callback()
    except expected:
        return
    raise AssertionError("Unsafe write or recovery was permitted")


def normal(module):
    """Verify one complete commit and an idempotent second invocation."""
    with example(module) as (root, before, after):
        assert module.commit(root, after, "complete") == "COMMITTED"
        assert snapshot(module, root) == after
        assert module.commit(root, after, "again") == "NO_CHANGE"
        assert module.recover(root, "complete") == "NO_CHANGE"
    return 3


def faults(module):
    """Roll back each possible ordinary partial-write failure."""
    for index in range(1, len(module.TARGETS) + 1):
        with example(module) as (root, before, after):
            reject(
                lambda: module.commit(root, after, "fault", fail_after=index),
                (OSError,),
            )
            assert snapshot(module, root) == before
            assert module.recover(root, "fault") == "NO_CHANGE"
    return len(module.TARGETS)


def crashes(module):
    """Recover even when a process stopped before journal update."""
    for index in range(1, len(module.TARGETS) + 1):
        with example(module) as (root, before, after):
            reject(
                lambda: module.commit(root, after, "crash", crash_after=index),
                (KeyboardInterrupt,),
            )
            reject(lambda: module.commit(root, after, "too-early"))
            assert module.recover(root, "crash") == "RECOVERED"
            assert snapshot(module, root) == before
            assert module.recover(root, "crash") == "NO_CHANGE"
    return len(module.TARGETS)


def locks(module):
    """Prevent a second acceptance process from taking the same lock."""
    with example(module) as (root, before, after):
        with module.locked(root):
            reject(lambda: module.commit(root, after, "racing"))
        assert snapshot(module, root) == before
    return 1


def postcheck(module):
    """Do not leave accepted pointers after a failed consistency check."""
    with example(module) as (root, before, after):
        def bad_verifier(_root):
            raise ValueError("Injected final audit failure")

        reject(
            lambda: module.commit(
                root, after, "postcheck", postcheck=bad_verifier
            )
        )
        assert snapshot(module, root) == before
    return 1


def tamper(module):
    """Never auto-repair an unknown third-party edit or damaged backup."""
    with example(module) as (root, before, after):
        reject(lambda: module.commit(
            root, after, "tamper", crash_after=2
        ), (KeyboardInterrupt,))
        path = root / ".work-state/CURRENT"
        path.write_bytes(b"UNEXPECTED")
        reject(lambda: module.recover(root, "tamper"))
        assert path.read_bytes() == b"UNEXPECTED"
    with example(module) as (root, before, after):
        reject(lambda: module.commit(
            root, after, "backup", crash_after=2
        ), (KeyboardInterrupt,))
        folder = root / module.TXNS / "backup"
        (folder / "before-1").write_bytes(b"TAMPERED")
        reject(lambda: module.recover(root, "backup"))
    return 2


def unsafe(module):
    """Reject a production root, symlink, and incomplete target list."""
    reject(lambda: module.commit(ROOT, {}, "production"))
    with example(module) as (root, before, after):
        reject(lambda: module.commit(root, dict(list(after.items())[:-1]),
                                     "missing"))
        path = root / ".work-state/CURRENT"
        path.unlink()
        path.symlink_to("/tmp")
        reject(lambda: module.commit(root, after, "symlink"))
    return 3


def linked_parents(module):
    """Reject lock and backup directories redirected to production."""
    with example(module) as (root, before, after):
        old = root / ".work-state"
        old.rename(root / ".work-safe")
        old.symlink_to(ROOT / ".work-state", target_is_directory=True)
        reject(lambda: module.commit(root, after, "linked-lock"))
    with example(module) as (root, before, after):
        parent = root / "artifacts/release-reconciliation-20261105-r1"
        parent.symlink_to(
            ROOT / "artifacts/release-reconciliation-20261105-r1",
            target_is_directory=True,
        )
        reject(lambda: module.commit(root, after, "linked-backup"))
    return 2


def main():
    """Show concise PASS/FAIL counts for the complete isolated suite."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_engine()
    results = {
        "normal": normal(module),
        "rollback": faults(module),
        "crash_recovery": crashes(module),
        "locking": locks(module),
        "postcheck_rollback": postcheck(module),
        "tamper_refusal": tamper(module),
        "unsafe_refusal": unsafe(module),
        "symlink_parent_refusal": linked_parents(module),
    }
    logger.info("RECEIPT_V2_ATOMIC_ENGINE=PASS scenarios={} groups={} "
                "production_writes=0", sum(results.values()), len(results))


if __name__ == "__main__":
    main()

