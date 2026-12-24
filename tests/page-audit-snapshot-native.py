"""Test immutable source analysis and checks under optimized Python."""

from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location(
    "page_audit", ROOT / "scripts/qr427-page-load-work-audit.py")
AUDIT = module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class Tests(unittest.TestCase):
    """Check explicit structural rejection and snapshot consistency."""

    def setUp(self) -> None:
        """Allocate isolated synthetic inputs."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "fixture.yaml"

    def test_structure(self) -> None:
        """Checks must remain enabled when Python runs with -O."""
        with self.assertRaises(AssertionError):
            AUDIT.sections(["      - id: page_home"] * 2, AUDIT.PAGE_PATTERN)
        with self.assertRaises(AssertionError):
            AUDIT.on_load(["        widgets:"])
        with self.assertRaises(AssertionError):
            AUDIT.on_load(["        on_load:"])
        self.path.write_text("missing pages\n")
        with self.assertRaises(AssertionError):
            AUDIT.assess(self.path)

    def test_digest(self) -> None:
        """Read once and bind all page statistics to the same bytes."""
        text = "\n".join(
            "      - id: " + name + "\n        on_load:\n"
            "          - script.execute: refresh\n        widgets:"
            for name in AUDIT.PAGES)
        text += "\n  - id: refresh\n    then:\n      - delay: 1s\n"
        raw = text.encode()
        self.path.write_bytes(raw)
        with patch.object(AUDIT, "read_snapshot",
                          wraps=AUDIT.read_snapshot) as reader:
            result = AUDIT.assess(self.path)
            reader.assert_called_once_with(self.path)
        self.assertEqual(result["source_sha256"], sha256(raw).hexdigest())
        self.assertEqual(result["detected_page_count"], 5)
        self.assertFalse(result["optical_fix_verified"])

    def test_oversize(self) -> None:
        """Reject input that exceeds the configured byte budget."""
        self.path.write_bytes(b"12345")
        with patch.object(AUDIT, "MAX_SOURCE_BYTES", 4):
            with self.assertRaises(ValueError):
                AUDIT.read_snapshot(self.path)

    def test_fifo(self) -> None:
        """Refuse a FIFO without blocking for a writer."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            AUDIT.read_snapshot(self.path)

    def test_mutation(self) -> None:
        """Reject changing modification metadata in the open file."""
        self.path.write_bytes(b"sample")
        before = self.path.stat()
        after = SimpleNamespace(st_mode=before.st_mode,
                                st_size=before.st_size,
                                st_mtime_ns=before.st_mtime_ns+1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(AUDIT.os, "fstat", side_effect=(before, after)):
            with self.assertRaises(ValueError):
                AUDIT.read_snapshot(self.path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
