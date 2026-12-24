"""Qualify synthetic human marker publication without hardware access."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "lcd-flicker-event-marker.py"
SPEC = spec_from_file_location("marker", SOURCE)
MODEL = module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


class Tests(unittest.TestCase):
    """Keep synthetic markers private, exclusive and distinct from acceptance."""

    def setUp(self) -> None:
        """Create a fresh synthetic test directory."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "synthetic.json"

    def test_time_modes(self) -> None:
        """Reject malformed direct-call time modes."""
        for at, now in ((None, False), ("2026-11-25T10:00:00Z", True),
                        (None, 1), ("x"*49, False), (123, False)):
            with self.assertRaises(ValueError):
                MODEL.event_datetime(at, now)
        self.assertEqual(MODEL.event_datetime(None, True).tzinfo, timezone.utc)

    def test_note_bounds(self) -> None:
        """Require explicit text and enforce the existing note limit."""
        for note in (None, 123, "x"*201):
            with self.assertRaises(ValueError):
                MODEL.marker_record("2026-11-25T10:00:00Z", False, note)
        record = MODEL.marker_record("2026-11-25T10:00:00Z", False, "x"*200)
        self.assertEqual(len(record["note"]), 200)
        self.assertFalse(record["device_contacted"])

    def test_exclusive(self) -> None:
        """Only one of eight concurrent synthetic publications may win."""
        record = {"synthetic": True}
        previous = os.umask(0o022)
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                outcomes = list(pool.map(self.attempt, range(8)))
        finally:
            os.umask(previous)
        self.assertEqual(sum(outcomes), 1)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.path.read_text()), record)

    def attempt(self, index: int) -> bool:
        """Attempt exclusive publication and report whether it won."""
        try:
            MODEL.publish_marker(self.path, {"synthetic": True})
        except FileExistsError:
            return False
        return True

    def test_cli_invalid(self) -> None:
        """Invalid CLI timestamps do not echo the supplied text."""
        secret = "PRIVATE_TEST_CANARY"
        result = subprocess.run(
            [sys.executable, str(SOURCE), "--at", secret,
             "--output", str(self.path)], capture_output=True, text=True,
            timeout=10, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(secret, result.stderr + result.stdout)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
