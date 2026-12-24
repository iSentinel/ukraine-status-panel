#!/usr/bin/env python3
"""Offline fault tests for recovery publication; never touch an environment."""
import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import entrypoint_recovery_io as io  # noqa: E402

OLD = (b"before", 0o600)
NEW = (b"after", 0o700)


class RecoveryIO(unittest.TestCase):
    """Exercise file and namespace fault boundaries in private fixtures."""

    def setUp(self) -> None:
        """Create a fresh fixture directory."""
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.target = Path(self.folder.name).resolve() / "tool"

    def test_new_and_existing(self) -> None:
        """Publish an exclusive new file and a checked replacement."""
        io.publish(self.target, None, OLD)
        self.assertEqual(io.observe(self.target), OLD)
        io.publish(self.target, OLD, NEW)
        self.assertEqual(io.observe(self.target), NEW)
        self.assertIsNone(io.observe(io.staged_path(self.target)))

    def test_file_sync(self) -> None:
        """A failed stage fsync never publishes a destination."""
        with patch.object(io.os, "fsync", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                io.publish(self.target, None, NEW)
        self.assertIsNone(io.observe(self.target))
        self.assertEqual(io.reconcile_stage(self.target, None, NEW), "BEFORE")

    def test_directory_sync_new(self) -> None:
        """A visible new file with failed directory sync is uncertain."""
        with patch.object(io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(io.PublicationUncertain):
                io.publish(self.target, None, NEW)
        self.assertEqual(io.reconcile_stage(self.target, None, NEW), "AFTER")

    def test_directory_sync_existing(self) -> None:
        """A replacement with failed directory sync must be reconciled."""
        io.publish(self.target, None, OLD)
        with patch.object(io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(io.PublicationUncertain):
                io.publish(self.target, OLD, NEW)
        self.assertEqual(io.reconcile_stage(self.target, OLD, NEW), "AFTER")

    def test_linked_stage(self) -> None:
        """Recover an exact stage left after link and before unlink."""
        temp = io.staged_path(self.target)
        io.stage(temp, *NEW)
        os.link(temp, self.target)
        self.assertEqual(io.reconcile_stage(self.target, None, NEW), "AFTER")
        self.assertIsNone(io.observe(temp))

    def test_unknown_stage(self) -> None:
        """Never remove incomplete or foreign bytes."""
        temp = io.staged_path(self.target)
        temp.write_bytes(b"partial")
        with self.assertRaises(ValueError):
            io.reconcile_stage(self.target, None, NEW)
        self.assertEqual(temp.read_bytes(), b"partial")

    def test_conflict(self) -> None:
        """Reject an existing destination without touching its bytes."""
        io.publish(self.target, None, OLD)
        with self.assertRaises(ValueError):
            io.publish(self.target, None, NEW)
        self.assertEqual(io.observe(self.target), OLD)

    def test_symlink(self) -> None:
        """Refuse symlink destinations and ancestors."""
        self.target.symlink_to(self.target.with_name("missing"))
        with self.assertRaises(OSError):
            io.publish(self.target, None, NEW)
        folder = self.target.with_name("alias")
        folder.symlink_to(self.target.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            io.publish(folder / "other", None, NEW)


def main() -> int:
    """Run the native suite with a conventional help and exit contract."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RecoveryIO)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("ENTRYPOINT_RECOVERY_IO=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
