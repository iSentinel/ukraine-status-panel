"""Exercise manual marker validation using isolated synthetic fixtures."""

from argparse import Namespace
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SOURCE = Path(__file__).with_name("manual-page-marker.py")
SPEC = spec_from_file_location("manual_marker", SOURCE)
MODEL = module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


def fixture(**changes: object) -> Namespace:
    """Provide explicit synthetic arguments, never an owner observation."""
    fields = {"from_page": "Home", "to_page": "Map",
              "observed": "not_evaluated",
              "at": "2026-11-08T22:47:33+02:00",
              "note": "SYNTHETIC TEST ONLY"}
    fields.update(changes)
    return Namespace(**fields)


class Tests(unittest.TestCase):
    """Check invalid fields without producing physical evidence."""

    def test_invalid_fields(self) -> None:
        """Reject malformed direct calls even without argparse."""
        cases = ({"from_page": "invalid"}, {"to_page": "Home"},
                 {"observed": True}, {"observed": "unknown"},
                 {"note": None}, {"note": "x" * 201},
                 {"at": None}, {"at": "x" * 49},
                 {"at": "2026-11-08T22:47:33"})
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                MODEL.marker(fixture(**changes))

    def test_synthetic_normalization(self) -> None:
        """Check UTC normalization without publishing a marker."""
        result = MODEL.marker(fixture())
        self.assertEqual(result["timestamp_utc"], "2026-11-08T20:47:33+00:00")
        self.assertEqual(result["observed"], "not_evaluated")
        self.assertFalse(result["visual_scanout_proven_by_tool"])
        self.assertFalse(result["device_contacted"])

    def test_exclusive_private(self) -> None:
        """Publish only a generic synthetic object with private mode."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.json"
            previous = os.umask(0o022)
            try:
                MODEL.publish_marker(path, {"synthetic": True})
                before = path.read_bytes()
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                with self.assertRaises(FileExistsError):
                    MODEL.publish_marker(path, {"synthetic": False})
                self.assertEqual(path.read_bytes(), before)
            finally:
                os.umask(previous)

    def test_invalid_cli(self) -> None:
        """Reject malformed time without echoing a synthetic canary."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.json"
            result = subprocess.run(
                [sys.executable, str(SOURCE), "--from-page", "Home",
                 "--to-page", "Map", "--observed", "not_evaluated",
                 "--at", "SYNTHETIC_CANARY", "--output", str(path)],
                capture_output=True, text=True, timeout=10, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("SYNTHETIC_CANARY", result.stderr + result.stdout)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
