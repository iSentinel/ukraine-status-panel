#!/usr/bin/env python3
"""Test read-only journal scanning with complete and damaged V2 fixtures."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load(name, filename):
    """Import a project module without executing any command-line action."""
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(engine, root):
    """Prepare a six-file acceptance-shaped temporary checkpoint."""
    before, after = {}, {}
    for index, name in enumerate(engine.TARGETS):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        original = None if index == 0 else f"OLD-{index}".encode()
        if original is not None:
            path.write_bytes(original)
        before[name] = original
        after[name] = f"NEW-{index}".encode()
    return before, after


def empty_case(scanner, engine):
    """Recognize a normal project with no release transaction journal."""
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        fixture(engine, root)
        result = scanner.scan(root)
        assert result["status"] == "CLEAN_NO_TRANSACTIONS"
        assert not result["files_modified"]
    return 1


def recorded_case(scanner, engine):
    """Recognize a finished transaction without declaring firmware accepted."""
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        _, after = fixture(engine, root)
        assert engine.commit(root, after, "complete") == "COMMITTED"
        result = scanner.scan(root)
        assert result["status"] == "CLEAN_RECORDED_HISTORY"
        assert not result["release_accepted_by_scan"]
    return 1


def crash_case(scanner, engine):
    """Expose an interrupted commit and verify the scanner never rolls back."""
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        _, after = fixture(engine, root)
        try:
            engine.commit(root, after, "interrupted", crash_after=3)
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("Crash injection did not stop the fixture")
        first = scanner.scan(root)
        assert first["status"] == "RECOVERY_REQUIRED"
        assert not first["recovery_performed"]
        assert engine.recover(root, "interrupted") == "RECOVERED"
        assert scanner.scan(root)["status"] == "CLEAN_RECORDED_HISTORY"
    return 1


def damaged_case(scanner, engine):
    """Do not silently accept a missing journal or corrupted checkpoint."""
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        before, after = fixture(engine, root)
        transaction = engine.prepare(root, "incomplete", before, after)
        (transaction / "journal.json").unlink()
        assert scanner.scan(root)["status"] == "MANUAL_REVIEW_REQUIRED"
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        _, after = fixture(engine, root)
        engine.commit(root, after, "modified")
        (root / ".work-state/CURRENT").write_bytes(b"OUTSIDE-CHANGE")
        assert scanner.scan(root)["status"] == "MANUAL_REVIEW_REQUIRED"
    return 2


def symlink_case(scanner, engine):
    """Reject a transaction directory pointing outside the fixture root."""
    with TemporaryDirectory(prefix="usp-receipt-v2-scan-") as folder:
        root = Path(folder)
        fixture(engine, root)
        parent = root / "artifacts/release-reconciliation-20261105-r1"
        parent.symlink_to("/tmp", target_is_directory=True)
        assert scanner.scan(root)["status"] == "MANUAL_REVIEW_REQUIRED"
    return 1


def main():
    """Require scanner PASS/FAIL cases with no production modification."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    scanner = load("usp_journal_scan_fixture",
                   "scripts/receipt_v2_journal_scan.py")
    engine = load("usp_journal_engine_fixture", "scripts/receipt_v2_atomic.py")
    protected = ROOT / ".work-state/firmware-progress.json"
    before = protected.read_bytes()
    passed = sum(func(scanner, engine) for func in (
        empty_case, recorded_case, crash_case, damaged_case, symlink_case
    ))
    assert protected.read_bytes() == before
    logger.info("RECEIPT_V2_JOURNAL_SCAN_NATIVE=PASS scenarios={} "
                "production_unchanged=true", passed)


if __name__ == "__main__":
    main()

