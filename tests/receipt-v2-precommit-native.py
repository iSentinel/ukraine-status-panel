#!/usr/bin/env python3
"""Reject a stale checkpoint changed after transaction backup but before commit."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def load_engine():
    """Load the isolated transaction code without running its CLI."""
    path = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_v2_precommit", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(tool, folder):
    """Construct six release-shaped files in an isolated directory."""
    before, after = {}, {}
    for index, name in enumerate(tool.TARGETS):
        source = folder / name
        source.parent.mkdir(parents=True, exist_ok=True)
        old = None if index == 0 else f"BEFORE-{index}".encode()
        if old is not None:
            source.write_bytes(old)
        before[name] = old
        after[name] = f"AFTER-{index}".encode()
    return before, after


def reject(call):
    """Require a stale precommit snapshot to refuse all writes."""
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Stale source was overwritten after backup")


def stale_snapshot(tool):
    """Reproduce an uncooperative writer before the first file replacement."""
    with TemporaryDirectory(prefix="usp-receipt-v2-precommit-") as name:
        root = Path(name)
        before, after = fixture(tool, root)
        journal = tool.prepare(root, "race", before, after)
        foreign = root / ".work-state/CURRENT"
        foreign.write_bytes(b"FOREIGN-CHANGED-CURRENT")
        reject(lambda: tool.commit_steps(root, journal, after))
        assert foreign.read_bytes() == b"FOREIGN-CHANGED-CURRENT"
        for key in tool.TARGETS:
            if key != ".work-state/CURRENT":
                assert tool.read_file(root / key) == before[key]
    return 1


def normal_snapshot(tool):
    """Allow unchanged originals to proceed through the original backup."""
    with TemporaryDirectory(prefix="usp-receipt-v2-precommit-") as name:
        root = Path(name)
        before, after = fixture(tool, root)
        journal = tool.prepare(root, "clean", before, after)
        record = tool.commit_steps(root, journal, after)
        assert record["status"] == "COMMITTING"
        for key in tool.TARGETS:
            assert tool.read_file(root / key) == after[key]
    return 1



def concurrent_midwrite(tool):
    """Preserve an outsider's changed file and block further acceptance."""
    with TemporaryDirectory(prefix="usp-receipt-v2-midwrite-") as name:
        root=Path(name)
        before,after=fixture(tool,root)
        foreign=root/".work-state/CURRENT"
        first=root/tool.TARGETS[0]
        original_write=tool.atomic_write

        def inject(target,blob,mode=0o644):
            original_write(target,blob,mode)
            if target==first:
                foreign.write_bytes(b"FOREIGN-MID-COMMIT")

        with patch.object(tool,"atomic_write",side_effect=inject):
            reject(lambda: tool.commit(root,after,"racing"))
        assert foreign.read_bytes()==b"FOREIGN-MID-COMMIT"
        assert tool.read_file(first)==after[tool.TARGETS[0]]
        journal=(root/tool.TXNS/"racing"/"journal.json")
        assert '"COMMITTING"' in journal.read_text()
        reject(lambda: tool.commit(root,after,"second"))
    return 1


def main():
    """Verify stale-snapshot refusal without touching production pointers."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = load_engine()
    protected = ROOT / ".work-state/firmware-progress.json"
    saved = protected.read_bytes()
    denied = stale_snapshot(tool) + concurrent_midwrite(tool)
    completed = normal_snapshot(tool)
    assert protected.read_bytes() == saved
    logger.info("V2_PRECOMMIT_SNAPSHOT=PASS refused={} completed={} "
                "production_unchanged=true", denied, completed)


if __name__ == "__main__":
    main()

