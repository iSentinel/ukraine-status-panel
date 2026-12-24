#!/usr/bin/env python3
"""Reject forged completed V2 transactions before opening a new release."""

import argparse
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def engine():
    """Load the six-file transaction module without invoking its CLI."""
    p = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_closed_history", p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def files(module, root):
    """Create a complete, disposable six-file release-shaped fixture."""
    after = {}
    for index, name in enumerate(module.TARGETS):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if index:
            path.write_bytes(f"OLD-{index}".encode())
        after[name] = f"NEW-{index}".encode()
    return after


def reject(call):
    """Require damaged transaction history to prevent another attempt."""
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Damaged completed history was trusted")


def forged_complete(module):
    """Refuse a PREPARED record falsely changed to COMMITTED."""
    with TemporaryDirectory(prefix="usp-receipt-v2-closed-") as folder:
        root = Path(folder)
        after = files(module, root)
        original = module.verify_before(root, after)
        tx = module.prepare(root, "forged", original, after)
        journal = tx / "journal.json"
        record = json.loads(journal.read_text())
        record["status"] = "COMMITTED"
        module.store_json(journal, record)
        reject(lambda: module.require_clean_transactions(root))
    return 1


def altered_complete(module):
    """Refuse finished history when one accepted file was changed."""
    with TemporaryDirectory(prefix="usp-receipt-v2-closed-") as folder:
        root = Path(folder)
        after = files(module, root)
        assert module.commit(root, after, "complete") == "COMMITTED"
        changed = root / ".work-state/CURRENT"
        changed.write_bytes(b"CHANGED_BY_OTHER_WRITER")
        reject(lambda: module.require_clean_transactions(root))
        assert changed.read_bytes() == b"CHANGED_BY_OTHER_WRITER"
    return 1


def linked_journal(module):
    """Refuse journal paths redirected through a symbolic link."""
    with TemporaryDirectory(prefix="usp-receipt-v2-closed-") as folder:
        root = Path(folder)
        after = files(module, root)
        assert module.commit(root, after, "complete") == "COMMITTED"
        journal = root / module.TXNS / "complete/journal.json"
        replacement = journal.with_name("journal-copy.json")
        replacement.write_bytes(journal.read_bytes())
        journal.unlink()
        journal.symlink_to(replacement)
        reject(lambda: module.require_clean_transactions(root))
    return 1


def normal_completed(module):
    """Allow authentic committed history and correctly recovered history."""
    with TemporaryDirectory(prefix="usp-receipt-v2-closed-") as folder:
        root = Path(folder)
        after = files(module, root)
        assert module.commit(root, after, "complete") == "COMMITTED"
        module.require_clean_transactions(root)
    with TemporaryDirectory(prefix="usp-receipt-v2-closed-") as folder:
        root = Path(folder)
        after = files(module, root)
        try:
            module.commit(root, after, "crash", crash_after=2)
        except KeyboardInterrupt:
            pass
        assert module.recover(root, "crash") == "RECOVERED"
        module.require_clean_transactions(root)
    return 2


def main():
    """Run completed-history checks without changing production files."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = engine()
    checkpoint = ROOT / ".work-state/firmware-progress.json"
    original = checkpoint.read_bytes()
    refused = forged_complete(module)
    refused += altered_complete(module)
    refused += linked_journal(module)
    good = normal_completed(module)
    assert checkpoint.read_bytes() == original
    logger.info("V2_FINALIZED_HISTORY=PASS refused={} good={} "
                "production_unchanged=true", refused, good)


if __name__ == "__main__":
    main()

