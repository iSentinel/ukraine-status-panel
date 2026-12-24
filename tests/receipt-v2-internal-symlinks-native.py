#!/usr/bin/env python3
"""Reject internal symbolic-link redirects in the V2 six-file transaction."""

import argparse
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")


def engine():
    """Load the fixture-only transaction code without its CLI."""
    source = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_v2_links", source)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def reject(callback):
    """Require a redirected file or folder to be rejected."""
    try:
        callback()
    except ValueError:
        return
    raise AssertionError("An internal symlink was trusted")


def parent_redirect(module):
    """Reject a symlink from .work-state to another local folder."""
    with TemporaryDirectory(prefix="usp-receipt-v2-links-") as name:
        root = Path(name)
        alternative = root / "real-state"
        alternative.mkdir()
        (root / ".work-state").symlink_to(alternative, target_is_directory=True)
        (alternative / "CURRENT").write_text("ACTUAL_LOCATION\n")
        reject(lambda: module.safe_file(root, ".work-state/CURRENT"))
        reject(lambda: module.safe_folder(root, ".work-state"))
    return 2


def backup_redirect(module):
    """Reject a nested backup symlink even when its destination is local."""
    with TemporaryDirectory(prefix="usp-receipt-v2-links-") as name:
        root = Path(name)
        base = root / "artifacts"
        base.mkdir()
        destination = root / "real-backup-folder"
        destination.mkdir()
        (base / "release-reconciliation-20261105-r1").symlink_to(
            destination, target_is_directory=True
        )
        reject(lambda: module.safe_folder(root, module.TXNS))
    return 1


def regular_paths(module):
    """Preserve normal fixture usage without changing installed firmware."""
    with TemporaryDirectory(prefix="usp-receipt-v2-links-") as name:
        root = Path(name)
        state = root / ".work-state"
        state.mkdir()
        (state / "CURRENT").write_bytes(b"KNOWN")
        assert module.safe_file(root, ".work-state/CURRENT").read_bytes() == b"KNOWN"
        assert module.safe_folder(root, ".work-state") == state
    return 1


def main():
    """Verify strict paths before any future signed production transaction."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = engine()
    denied = parent_redirect(module) + backup_redirect(module)
    normal = regular_paths(module)
    logger.info("V2_INTERNAL_SYMLINKS=PASS rejected={} normal={} "
                "production_writes=0", denied, normal)


if __name__ == "__main__":
    main()

