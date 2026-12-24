"""Validate bounded Map-exit snapshots and unsigned numeric fields."""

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
    "map_trace", ROOT / "scripts/qr427-map-exit-trace-analyzer.py")
AUDIT = module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class Tests(unittest.TestCase):
    """Keep malformed numeric markers out of aggregate results."""

    def setUp(self) -> None:
        """Create isolated synthetic inputs."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private.log"

    def test_timestamps(self) -> None:
        """Reject oversized and negative clocks without rejecting wrap."""
        self.assertIsNone(AUDIT.elapsed(2**32+1, 2))
        self.assertIsNone(AUDIT.elapsed(-1, 0))
        self.assertEqual(AUDIT.elapsed(2**32-5, 7), 12)
        events, invalid = AUDIT.scan([
            "QR427_MAP_EXIT_REQ ms=4294967297 from=1 to=0",
            "QR427_MAP_EXIT_REQ ms=10 from=1 to=0",
            "QR427_MAP_EXIT_ON_LOAD ms=4294967310 from=1 to=0"])
        self.assertEqual(len(events), 1)
        self.assertEqual(invalid, {"request": 1, "loaded": 1, "profile": 0})
        self.assertIsNone(events[0]["on_load_delta_ms"])

    def test_profile_fields(self) -> None:
        """Reject invalid flags and oversized numeric profile fields."""
        req = "QR427_MAP_EXIT_REQ ms=10 from=1 to=0"
        profile = ("TRANSITION_PROFILE page=0 animated=0 requested_ms=350 "
                   "frames=2 first_ms=3 end_ms=10 loaded_ms=4 "
                   "render_max_ms=5 gap_max_ms=6 loaded=1 complete=1")
        for old, new in (("complete=1", "complete=2"),
                         ("loaded=1", "loaded=9"),
                         ("frames=2", "frames=4294967296"),
                         ("first_ms=3", "first_ms=4294967296")):
            events, invalid = AUDIT.scan([req, profile.replace(old, new)])
            self.assertEqual(invalid["profile"], 1)
            self.assertIsNone(events[0]["profile"])

    def test_digest(self) -> None:
        """Bind the digest to one read, preserving newline semantics."""
        raw = b"QR427_MAP_EXIT_REQ ms=10 from=1 to=0\r\nQR427_MAP_EXIT_ON_LOAD ms=13 from=1 to=0\r"
        self.path.write_bytes(raw)
        with patch.object(AUDIT, "read_snapshot",
                          wraps=AUDIT.read_snapshot) as reader:
            result = AUDIT.analyze(self.path)
            reader.assert_called_once_with(self.path)
        self.assertEqual(result["input_sha256"], sha256(raw).hexdigest())
        self.assertEqual(result["routes"]["Map_to_Home"]["on_load_ms_max"], 3)

    def test_bounds(self) -> None:
        """Reject a FIFO and an oversized log."""
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            AUDIT.analyze(self.path)
        self.path.unlink()
        self.path.write_bytes(b"12345")
        with patch.object(AUDIT, "MAX_BYTES", 4):
            with self.assertRaises(ValueError):
                AUDIT.analyze(self.path)

    def test_mutation(self) -> None:
        """Reject a metadata change during the snapshot read."""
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
