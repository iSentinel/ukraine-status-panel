"""Test bounded long-capture analysis without contacting the device."""

from hashlib import sha256
from pathlib import Path
import os
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = runpy.run_path(str(ROOT / "tests/review471/long-evidence-check.py"))
MODEL = FIXTURE["MODULE"]


class Tests(unittest.TestCase):
    """Verify snapshot consistency, strict types and private publication."""

    def setUp(self) -> None:
        """Create isolated evidence paths."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "capture.jsonl"

    def test_snapshot_digest(self) -> None:
        """Derive statistics and digest from a single bounded read."""
        FIXTURE["saves"](self.path, FIXTURE["synthetic"]())
        raw = self.path.read_bytes()
        namespace = MODEL["analyse"].__globals__
        with patch.dict(namespace, {"read_snapshot": lambda path: raw}):
            result = MODEL["analyse"](self.path.with_name("absent"))
        self.assertEqual(result["raw_sha256"], sha256(raw).hexdigest())
        self.assertEqual(result["samples"], 121)

    def test_types(self) -> None:
        """Reject Boolean service counters and floating sample counts."""
        for index, key, value in ((0, "services_invoked", False),
                                  (-1, "samples", 121.0),
                                  (0, "available_sensors", None)):
            rows = FIXTURE["synthetic"]()
            rows[index][key] = value
            FIXTURE["saves"](self.path, rows)
            with self.assertRaises(ValueError):
                MODEL["analyse"](self.path)

    def test_bounds(self) -> None:
        """Reject FIFO, final symlink and excessive bytes."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            MODEL["read_snapshot"](self.path)
        self.path.unlink()
        self.path.write_bytes(b"12345")
        alias = self.path.with_name("alias")
        alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            MODEL["read_snapshot"](alias)
        with patch.dict(MODEL["read_snapshot"].__globals__, {"MAX_BYTES": 4}):
            with self.assertRaises(ValueError):
                MODEL["read_snapshot"](self.path)

    def test_mutation(self) -> None:
        """Reject a simulated modification during reading."""
        self.path.write_bytes(b"sample")
        before = self.path.stat()
        after = SimpleNamespace(st_size=before.st_size,
                                st_mode=before.st_mode,
                                st_mtime_ns=before.st_mtime_ns+1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(os, "fstat", side_effect=(before, after)):
            with self.assertRaises(ValueError):
                MODEL["read_snapshot"](self.path)

    def test_output(self) -> None:
        """Preserve private and exclusive report creation."""
        old = os.umask(0o022)
        try:
            MODEL["save_report"](self.path, {"status": "NO_GO"})
        finally:
            os.umask(old)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            MODEL["save_report"](self.path, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
