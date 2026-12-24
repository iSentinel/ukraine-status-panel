"""Exercise bounded snapshots and digest binding without hardware access."""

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
    "render_audit", ROOT / "scripts/qr427-shared-render-phase-audit.py")
AUDIT = module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class Tests(unittest.TestCase):
    """Check snapshot consistency and explicit rejection of unsafe input."""

    def setUp(self) -> None:
        """Allocate isolated synthetic files."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private.log"

    def test_digest(self) -> None:
        """Hash exactly the bytes used for numeric analysis."""
        raw = b"Native RGB frame completion was late\r\nLVGL_FLUSH_WAIT_PROFILE seq=1 wait_ms=19 complete=YES\r"
        self.path.write_bytes(raw)
        with patch.object(AUDIT, "read_snapshot",
                          wraps=AUDIT.read_snapshot) as reader:
            result = AUDIT.analyze(self.path)
            reader.assert_called_once_with(self.path)
        self.assertEqual(result["input_sha256"], sha256(raw).hexdigest())
        self.assertEqual(result["rgb_late_completion_markers"], 1)
        self.assertEqual(result["sampled_wait_records"], 1)
        self.assertEqual(result["wait_ms_selected_records"]["max"], 19)

    def test_oversize(self) -> None:
        """Reject input before reading beyond the configured byte budget."""
        self.path.write_bytes(b"12345")
        with patch.object(AUDIT, "MAX_BYTES", 4):
            with self.assertRaises(ValueError):
                AUDIT.analyze(self.path)

    def test_fifo(self) -> None:
        """Refuse a FIFO without blocking for a writer."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            AUDIT.analyze(self.path)

    def test_mutation(self) -> None:
        """Reject changed modification metadata in the open snapshot."""
        self.path.write_bytes(b"sample")
        before = self.path.stat()
        after = SimpleNamespace(st_mode=before.st_mode,
                                st_size=before.st_size,
                                st_mtime_ns=before.st_mtime_ns+1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(AUDIT.os, "fstat", side_effect=(before, after)):
            with self.assertRaises(ValueError):
                AUDIT.analyze(self.path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
