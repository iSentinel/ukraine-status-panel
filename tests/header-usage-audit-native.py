"""Synthetic regression for bounded header inventory; no live build access."""

import importlib.util
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
SPEC = importlib.util.spec_from_file_location(
    "header_usage_audit", ROOT/"scripts/audit-header-usage.py")
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class Tests(unittest.TestCase):
    """Keep reference classification and failure handling conservative."""

    def setUp(self) -> None:
        """Use an isolated synthetic source tree."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root/"include").mkdir()
        self.header = self.root/"include/example.h"
        self.header.write_text("/* example */")
        self.source = self.root/"test.cpp"
        self.source.write_text('#include "example.h"\n')

    def test_reference(self) -> None:
        """Preserve literal references and never authorize deletion."""
        with patch.object(AUDIT, "ROOT", self.root), patch.object(
                AUDIT, "text_files", return_value=[self.header, self.source]):
            refs, counts = AUDIT.references([self.header])
            self.assertEqual(refs[self.header], ["test.cpp"])
            self.assertEqual(counts, {"include": 1, "test.cpp": 1})
            row = AUDIT.header_row(self.header, set(), refs[self.header])
            self.assertFalse(row["deletion_authorized"])

    def test_bounds(self) -> None:
        """Reject oversize, symlink and FIFO without blocking."""
        with self.assertRaises(ValueError):
            AUDIT.bounded_text(self.source, 1)
        link = self.root/"link.cpp"
        link.symlink_to(self.source)
        with self.assertRaises(OSError):
            AUDIT.bounded_text(link)
        fifo = self.root/"fifo.cpp"
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            AUDIT.bounded_text(fifo)

    def test_scan_budget(self) -> None:
        """Reject an incomplete scan instead of silently omitting files."""
        with patch.object(AUDIT, "SCAN_LIMIT", 1), patch.object(
                AUDIT, "text_files", return_value=[self.source]):
            with self.assertRaises(ValueError):
                AUDIT.references([self.header])

    def test_ninja_failure(self) -> None:
        """Do not parse incomplete or nonzero Ninja capture."""
        for status, reason in ((1, "exit"), (-9, "timeout"), (-9, "output_limit")):
            with patch.object(AUDIT, "capture", return_value=(status, reason)):
                with self.assertRaises(ValueError):
                    AUDIT.production_dependencies(Path("/unused"), self.root)

    def test_ninja_success(self) -> None:
        """Parse the original dependency structure in a controlled fixture."""
        output = self.root/"ninja-dependencies.txt"
        output.write_text("a.o: #deps 1, deps mtime 1 (VALID)\n    "+str(self.header)+"\n")
        with patch.object(AUDIT, "capture", return_value=(0, "exit")):
            deps, count, digest = AUDIT.production_dependencies(Path("/unused"), self.root)
            self.assertEqual(deps, {self.header})
            self.assertEqual(count, 1)
            self.assertEqual(digest, AUDIT.digest(output))


if __name__ == "__main__":
    unittest.main(verbosity=2)
