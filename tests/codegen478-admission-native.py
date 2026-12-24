#!/usr/bin/env python3
"""Scoped approval and export admission tests on private fixtures."""
from __future__ import annotations

import argparse
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import codegen478_export as exporter  # noqa: E402

MODULE = runpy.run_path(str(ROOT / "scripts/admit-codegen478.py"))
G = MODULE["launch"].__globals__
PIN = "a" * 64
RUNNER = "b" * 64


class AdmissionTests(unittest.TestCase):
    """No test launches the actual candidate."""

    def setUp(self) -> None:
        """Create fresh owner-only fixture paths."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.approval = self.root / "approval"
        self.plan: dict[str, Any] = {
            "output": str(self.root / "output"),
            "attempt": str(self.root / "attempt"),
            "quota_bytes": 268435456}

    def approve(self) -> None:
        """Write an exact synthetic decision only in scratch."""
        self.approval.write_bytes(MODULE["approval_value"](PIN, RUNNER))
        self.approval.chmod(0o600)

    def test_approval(self) -> None:
        """Accept only an exact canonical synthetic record."""
        self.approve()
        MODULE["check_approval"](self.approval, PIN, RUNNER)

    def test_missing(self) -> None:
        """Missing approval blocks."""
        with self.assertRaises(OSError):
            MODULE["check_approval"](self.approval, PIN, RUNNER)

    def test_wrong_runner(self) -> None:
        """Changing runner hash invalidates decision."""
        self.approve()
        with self.assertRaises(ValueError):
            MODULE["check_approval"](self.approval, PIN, "c" * 64)

    def test_wrong_plan(self) -> None:
        """Changing plan hash invalidates decision."""
        self.approve()
        with self.assertRaises(ValueError):
            MODULE["check_approval"](self.approval, "c" * 64, RUNNER)

    def test_malformed(self) -> None:
        """Extra bytes cannot silently extend the approval schema."""
        self.approve()
        with self.approval.open("ab") as stream:
            stream.write(b" ")
        with self.assertRaises(ValueError):
            MODULE["check_approval"](self.approval, PIN, RUNNER)

    def test_exposed(self) -> None:
        """Exposed or symlinked decisions are rejected."""
        self.approve()
        self.approval.chmod(0o644)
        with self.assertRaises(ValueError):
            MODULE["check_approval"](self.approval, PIN, RUNNER)
        self.approval.chmod(0o600)
        link = self.root / "alias"
        link.symlink_to(self.approval)
        with self.assertRaises(ValueError):
            MODULE["check_approval"](link, PIN, RUNNER)

    def test_wrong_pin_no_gate(self) -> None:
        """An incorrect CLI plan cannot reach even the original gate."""
        with patch.dict(G, {"old_gate": lambda: self.fail("gate invoked")}):
            with self.assertRaises(ValueError):
                MODULE["launch"]("c" * 64, RUNNER)

    def test_prepare(self) -> None:
        """Preparation is exclusive and cannot repeat."""
        MODULE["prepare"](self.plan)
        with self.assertRaises(ValueError):
            MODULE["prepare"](self.plan)

    def test_partial(self) -> None:
        """A partially reserved path blocks all future preparation."""
        Path(self.plan["attempt"]).mkdir()
        with self.assertRaises(ValueError):
            MODULE["prepare"](self.plan)
        self.assertFalse(Path(self.plan["output"]).exists())

    def test_symlink(self) -> None:
        """A dangling reservation alias is not absence."""
        Path(self.plan["output"]).symlink_to(self.root / "missing")
        with self.assertRaises(ValueError):
            MODULE["prepare"](self.plan)

    def exported(self) -> Path:
        """Export a synthetic valid source inventory."""
        MODULE["prepare"](self.plan)
        src = self.root / "source"
        src.mkdir(mode=0o700)
        build = src / ".esphome/build/usp-esphome-migration-preview-0-115-478"
        (build / "src").mkdir(parents=True)
        (build / "src/main.cpp").write_text("fixture")
        (build / "CMakeLists.txt").write_text("fixture")
        (build / "src/CMakeLists.txt").write_text("fixture")
        out = Path(self.plan["output"])
        exporter.export(src, out / "export", out / "export-journal")
        return out

    def test_valid_export(self) -> None:
        """Independently verify the fixture manifest and required files."""
        self.exported()
        self.assertEqual(MODULE["verify_output"](self.plan), 3)

    def test_modified_export(self) -> None:
        """A modified output is not accepted."""
        out = self.exported()
        next((out / "export").rglob("main.cpp")).write_text("changed")
        with self.assertRaises(ValueError):
            MODULE["verify_output"](self.plan)

    def test_partial_export(self) -> None:
        """A missing terminal marker is not success."""
        out = self.exported()
        (out / "export-journal/RESULT").unlink()
        with self.assertRaises(OSError):
            MODULE["verify_output"](self.plan)


    def test_wrong_tree(self) -> None:
        """Names outside the candidate build tree do not qualify."""
        MODULE["prepare"](self.plan)
        src = self.root / "source"
        src.mkdir(mode=0o700)
        (src / "src").mkdir()
        for rel in ("src/main.cpp", "CMakeLists.txt", "src/CMakeLists.txt"):
            (src / rel).write_text("fixture")
        out = Path(self.plan["output"])
        exporter.export(src, out / "export", out / "export-journal")
        with self.assertRaises(ValueError):
            MODULE["verify_output"](self.plan)

    def test_command(self) -> None:
        """Bind the exact namespace and launcher arguments."""
        plan = {**self.plan, "launcher": {"path": "fixture.sh"}}
        with tempfile.TemporaryDirectory(prefix="usp-478-", dir="/tmp") as temp:
            cmd = MODULE["command"](plan, Path(temp))
            self.assertEqual(cmd[:8], ("/usr/bin/unshare", "-m", "-n",
                                      "--pid", "--fork", "--kill-child=SIGKILL",
                                      "--propagation", "private"))
            self.assertEqual(cmd[-3:], (str(ROOT / "fixture.sh"), temp,
                                       plan["output"]))


def main() -> int:
    """Run the isolated admission suite."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(AdmissionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("CODEGEN_ADMISSION_NATIVE=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
