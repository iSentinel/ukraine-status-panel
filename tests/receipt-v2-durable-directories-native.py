#!/usr/bin/env python3
"""Check durable backup directory creation before staging release bytes."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def engine():
    """Load the isolated V2 engine without using any production write path."""
    p = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_durable_folders", p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(module, root):
    """Construct original and proposed bytes for exactly six targets."""
    before, after = {}, {}
    for index, name in enumerate(module.TARGETS):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        old = None if index == 0 else f"BEFORE-{index}".encode()
        if old is not None:
            target.write_bytes(old)
        before[name] = old
        after[name] = f"AFTER-{index}".encode()
    return before, after


def durable_folders_before_backups(module):
    """Require every missing ancestor to be synced before evidence writes."""
    with TemporaryDirectory(prefix="usp-receipt-v2-durable-") as folder:
        root = Path(folder)
        before, after = fixture(module, root)
        called = []
        original_sync = module.sync_folder
        original_backup = module.write_exclusive

        def sync(path):
            original_sync(path)
            called.append(("sync", Path(path)))

        def backup(path, blob):
            tx_root = root / module.TXNS
            assert ("sync", tx_root.parent) in called
            assert ("sync", tx_root) in called
            return original_backup(path, blob)

        with patch.object(module, "sync_folder", side_effect=sync):
            with patch.object(module, "write_exclusive", side_effect=backup):
                tx = module.prepare(root, "durable", before, after)
        assert (tx / "journal.json").is_file()
    return 1


def existing_directory(module):
    """Keep valid pre-existing journal directories without failures."""
    with TemporaryDirectory(prefix="usp-receipt-v2-durable-") as folder:
        root = Path(folder)
        before, after = fixture(module, root)
        (root / module.TXNS).mkdir(parents=True)
        tx = module.prepare(root, "existing", before, after)
        assert (tx / "journal.json").is_file()
    return 1


def main():
    """Run disposable durability checks without changing accepted firmware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = engine()
    checkpoint = ROOT / ".work-state/firmware-progress.json"
    previous = checkpoint.read_bytes()
    results = durable_folders_before_backups(tool) + existing_directory(tool)
    assert checkpoint.read_bytes() == previous
    logger.info("V2_DURABLE_DIRECTORIES=PASS scenarios={} production_writes=0",
                results)


if __name__ == "__main__":
    main()

