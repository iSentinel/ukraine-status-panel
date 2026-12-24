#!/usr/bin/env python3
"""Private export contract tests on temporary trees."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import codegen478_export as ex  # noqa: E402


class ExportTests(unittest.TestCase):
    """Exercise real files and deliberate faults in scratch directories."""

    def setUp(self) -> None:
        """Create disjoint private roots."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.src, self.dst, self.journal = (root / n for n in ("s", "d", "j"))
        for p in (self.src, self.dst, self.journal):
            p.mkdir(mode=0o700)
        (self.src / "good").write_bytes(b"fixture")

    def perform(self) -> dict[str, object]:
        """Export the current fixture."""
        return ex.export(self.src, self.dst, self.journal)

    def rejected(self) -> None:
        """Check pre-claim rejection leaves the destination untouched."""
        with self.assertRaises((ValueError, OSError)):
            self.perform()
        self.assertFalse(list(self.dst.iterdir()))
        self.assertFalse(list(self.journal.iterdir()))

    def test_success(self) -> None:
        """Verify data, empty directory and one-shot markers."""
        (self.src / "empty").mkdir()
        result = self.perform()
        self.assertEqual(result["bytes"], 7)
        self.assertEqual((self.dst / "good").read_bytes(), b"fixture")
        self.assertTrue((self.dst / "empty").is_dir())
        self.assertTrue((self.journal / "RESULT").is_file())
        with self.assertRaises(ValueError):
            self.perform()

    def test_symlink(self) -> None:
        """Reject a symbolic link."""
        (self.src / "link").symlink_to(self.src / "good")
        self.rejected()

    def test_directory_symlink(self) -> None:
        """Reject a directory alias."""
        (self.src / "link").symlink_to(self.dst, target_is_directory=True)
        self.rejected()

    def test_fifo(self) -> None:
        """Reject special files without blocking."""
        os.mkfifo(self.src / "pipe")
        self.rejected()

    def test_hardlink(self) -> None:
        """Reject multiple links to a regular file."""
        os.link(self.src / "good", self.src / "link")
        self.rejected()

    def test_compiled(self) -> None:
        """Reject case-insensitive compiled suffixes."""
        (self.src / "firmware.BIN").touch()
        self.rejected()

    def test_byte_limit(self) -> None:
        """Reject a sparse file larger than the entire quota."""
        with (self.src / "big").open("wb") as stream:
            stream.truncate(ex.LIMIT + 1)
        self.rejected()

    def test_inode_limit(self) -> None:
        """Apply the object count limit to directories as well as files."""
        (self.src / "one").mkdir()
        with patch.object(ex, "INODES", 2):
            self.rejected()

    def test_empty(self) -> None:
        """Reject a tree without regular files."""
        (self.src / "good").unlink()
        self.rejected()

    def test_destination(self) -> None:
        """Never overwrite a pre-existing output."""
        p = self.dst / "good"
        p.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            self.perform()
        self.assertEqual(p.read_bytes(), b"keep")
        self.assertFalse(list(self.journal.iterdir()))

    def test_permissions(self) -> None:
        """Reject an exposed destination root."""
        self.dst.chmod(0o755)
        self.rejected()

    def test_claim_fault(self) -> None:
        """Retain the claim on a copy failure and forbid retry."""
        with patch.object(ex, "copy_row", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.perform()
        self.assertTrue((self.journal / "INTENT").is_file())
        self.assertFalse((self.journal / "RESULT").exists())
        with self.assertRaises(ValueError):
            self.perform()

    def test_source_mutation(self) -> None:
        """Detect a change between inventory and file open."""
        original = ex.copy_row
        def change(source: Path, dest: Path, row: ex.Row) -> dict:
            """Modify the inventoried source before opening it."""
            (source / row.relative).write_bytes(b"changed")
            return original(source, dest, row)
        with patch.object(ex, "copy_row", side_effect=change):
            with self.assertRaises(ValueError):
                self.perform()
        self.assertFalse((self.journal / "RESULT").exists())

    def test_destination_mutation(self) -> None:
        """Detect a destination mutation before terminal publication."""
        original = ex.verify
        def change(dest: Path, expected: dict, dirs: set) -> None:
            """Change the copied data before independent verification."""
            (dest / "good").write_bytes(b"changed")
            original(dest, expected, dirs)
        with patch.object(ex, "verify", side_effect=change):
            with self.assertRaises(ValueError):
                self.perform()
        self.assertFalse((self.journal / "RESULT").exists())


    def test_sync_failure(self) -> None:
        """A synchronization error must not authorize another copy."""
        with patch.object(ex.io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.perform()
        self.assertTrue((self.journal / "INTENT").is_file())
        self.assertFalse((self.journal / "RESULT").exists())
        with self.assertRaises(ValueError):
            self.perform()

    def test_terminal_failure(self) -> None:
        """Preserve copied bytes and claim on terminal publication fault."""
        publish = ex.io.publish

        def fail_result(path: Path, before: tuple | None,
                        after: tuple) -> None:
            """Fail only the result transition."""
            if path.name == "RESULT":
                raise OSError("fault")
            publish(path, before, after)

        with patch.object(ex.io, "publish", side_effect=fail_result):
            with self.assertRaises(OSError):
                self.perform()
        self.assertEqual((self.dst / "good").read_bytes(), b"fixture")
        self.assertFalse((self.journal / "RESULT").exists())
        with self.assertRaises(ValueError):
            self.perform()


def main() -> int:
    """Run the native export suite."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ExportTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("CODEGEN_EXPORT_NATIVE=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
