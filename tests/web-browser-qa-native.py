#!/usr/bin/env python3
"""Test fixed browser matrix and failure gates without launching Chromium."""

import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location(
    "browser_qa", ROOT / "scripts/run-web-browser-qa.py")
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)


class Tests(unittest.TestCase):
    """Exercise synthetic evidence and mandatory isolation preflight."""

    def test_matrix(self) -> None:
        """Require all twelve fixtures against both fixed assets."""
        full = MODEL.matrix("full")
        self.assertEqual(len(full), 24)
        self.assertEqual(len({row[0] for row in full}), 24)
        self.assertEqual(len(MODEL.matrix("smoke")), 2)
        with self.assertRaises(ValueError):
            MODEL.matrix("unknown")

    def test_verdict(self) -> None:
        """A zero exit without the terminal marker is insufficient."""
        with TemporaryDirectory() as name:
            log = Path(name) / "case.log"
            for text, code, reason, expected in (
                    ("MARK=PASS details\n", 0, "exit", True),
                    ("MARK=PASS_BAD\n", 0, "exit", False),
                    ("MARK=PASS\nlate error\n", 0, "exit", False),
                    ("MARK=PASS\n", 1, "exit", False),
                    ("MARK=PASS\n", 0, "timeout", False),
                    ("", 0, "exit", False)):
                log.write_text(text)
                self.assertEqual(MODEL.verdict(code, reason, log, "MARK=PASS"),
                                 expected)

    def test_isolation_failure(self) -> None:
        """A denied namespace prevents all browser case launches."""
        with TemporaryDirectory() as name:
            with patch.object(MODEL, "capture", return_value=(1, "exit")) as cap:
                self.assertFalse(MODEL.preflight(Path(name), {}))
                self.assertEqual(cap.call_count, 1)

    def test_namespace_contract(self) -> None:
        """Require the isolated namespace and loopback-only interface list."""
        import json
        with TemporaryDirectory() as name:
            out = Path(name)
            for namespace, interfaces in (("net:[parent]", ["lo"]),
                                          ("net:[child]", ["lo", "eth0"])):
                (out / "isolation.private.log").write_text(json.dumps({
                    "net": namespace, "interfaces": interfaces}))
                with patch.object(MODEL.os, "readlink", return_value="net:[parent]"), patch.object(
                        MODEL, "capture", return_value=(0, "exit")) as cap:
                    self.assertFalse(MODEL.preflight(out, {}))
                    self.assertEqual(cap.call_count, 1)

    def test_environment(self) -> None:
        """Only the fixed minimal environment reaches child processes."""
        with TemporaryDirectory() as name:
            env = MODEL.environment(Path(name))
            self.assertEqual(env["USP_RUN_LIVE"], "0")
            self.assertNotIn("USP_PLAYWRIGHT_MODULE", env)
            self.assertEqual(Path(env["HOME"]).stat().st_mode & 0o777, 0o700)


if __name__ == "__main__":
    unittest.main(verbosity=2)
