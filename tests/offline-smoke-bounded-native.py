"""Verify bounded smoke subprocesses using harmless local fixtures."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = spec_from_file_location("smoke", ROOT / "scripts/shelly-lcd-offline-smoke.py")
MODEL = module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


class Tests(unittest.TestCase):
    """Exercise real local subprocesses and private output."""

    def setUp(self) -> None:
        """Create a synthetic test tree without external access."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "tests").mkdir()
        self.script = self.root / "tests" / "mains-header-native.py"

    def run_fixture(self, code: str) -> dict:
        """Run only the synthetic child inside its temporary directory."""
        self.script.write_text(code)
        with patch.object(MODEL, "ROOT", self.root):
            return MODEL.run_test(self.script.name, ())

    def test_success_and_failure(self) -> None:
        """Preserve exit code and omit raw child content."""
        for code in (0, 3):
            row = self.run_fixture(
                f"print('PRIVATE_CANARY'); raise SystemExit({code})")
            self.assertEqual(row["exit"], code)
            self.assertEqual(row["result"], "PASS" if code == 0 else "FAIL")
            self.assertNotIn("PRIVATE_CANARY", str(row))

    def test_output_limit(self) -> None:
        """Excess child output must not produce a successful test."""
        with patch.object(MODEL, "LOG_LIMIT", 1024):
            row = self.run_fixture("print('x' * 8192)")
        self.assertEqual(row["result"], "FAIL")
        self.assertEqual(row["output_tail"], "Output limit exceeded")

    def test_private_report(self) -> None:
        """Require private mode and reject duplicate report publication."""
        path = self.root / "report.jsonl"
        row = {"test": "fixture", "result": "PASS", "exit": 0,
               "elapsed_s": 0, "output_tail": "omitted"}
        previous = os.umask(0o022)
        try:
            with patch.object(MODEL, "TESTS", (("fixture", ()),)), patch.object(
                    MODEL, "run_test", return_value=row):
                MODEL.execute(path)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                before = path.read_bytes()
                with self.assertRaises(FileExistsError):
                    MODEL.execute(path)
                self.assertEqual(path.read_bytes(), before)
        finally:
            os.umask(previous)


if __name__ == "__main__":
    unittest.main(verbosity=2)
