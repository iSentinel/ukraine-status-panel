#!/usr/bin/env python3
"""Offline single-attempt operator contract regression."""
import argparse
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loguru import logger

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import entrypoint_recovery_io as io  # noqa: E402
from entrypoint_recovery_state import Change, Recovery  # noqa: E402

OPS = runpy.run_path(str(SCRIPTS / "recover-entrypoints478.py"))
OLD = (b"before", 0o600)
NEW = (b"after", 0o600)
BIN = (b"entrypoint", 0o700)


class OperatorContract(unittest.TestCase):
    """Exercise only private fixture paths; no candidate mutations."""

    def setUp(self) -> None:
        """Create the initial two-target plan without a claimed attempt."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        (self.root / "bin").mkdir()
        (self.root / "lib").mkdir()
        self.tool = self.root / "bin/tool"
        self.record = self.root / "lib/RECORD"
        io.publish(self.record, None, OLD)
        self.tx = Recovery(self.root, (
            Change(Path("bin/tool"), None, BIN),
            Change(Path("lib/RECORD"), OLD, NEW)))

    def test_approval(self) -> None:
        """Reject missing or different plan identities."""
        for value in (None, "", "0" * 64):
            with self.assertRaises(ValueError):
                OPS["require_approval"](value)
        OPS["require_approval"](OPS["PIN"])

    def test_commit_single_attempt(self) -> None:
        """Commit once and verify terminal replay without reapplying."""
        self.assertEqual(OPS["execute_once"](self.tx), "COMMITTED")
        self.assertEqual(OPS["reconcile_once"](self.tx), "COMMITTED")
        with self.assertRaises(ValueError):
            OPS["execute_once"](self.tx)
        self.assertEqual(io.observe(self.tool), BIN)
        self.assertEqual(io.observe(self.record), NEW)

    def test_claim_only(self) -> None:
        """A consumed claim before PREPARED never permits a fresh apply."""
        OPS["claim_attempt"](self.tx)
        self.assertEqual(OPS["reconcile_once"](self.tx),
                         "NOT_STARTED_ATTEMPT_CONSUMED")
        with self.assertRaises(FileExistsError):
            OPS["execute_once"](self.tx)
        self.assertIsNone(io.observe(self.tool))
        self.assertEqual(io.observe(self.record), OLD)

    def test_partial_reconcile(self) -> None:
        """Restore known partial application and refuse a second attempt."""
        OPS["claim_attempt"](self.tx)
        self.tx.mark("PREPARED")
        io.publish(self.tool, None, BIN)
        self.assertEqual(OPS["reconcile_once"](self.tx), "ROLLED_BACK")
        self.assertIsNone(io.observe(self.tool))
        self.assertEqual(io.observe(self.record), OLD)
        with self.assertRaises(ValueError):
            OPS["execute_once"](self.tx)

    def test_claim_sync_fault(self) -> None:
        """A visible claim with uncertain sync still consumes the attempt."""
        with patch.object(io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                OPS["execute_once"](self.tx)
        self.assertEqual(OPS["reconcile_once"](self.tx),
                         "NOT_STARTED_ATTEMPT_CONSUMED")
        self.assertIsNone(io.observe(self.tool))

    def test_preflight_conflict(self) -> None:
        """Do not consume an attempt when existing targets conflict."""
        io.publish(self.tool, None, BIN)
        with self.assertRaises(ValueError):
            OPS["execute_once"](self.tx)
        self.assertIsNone(io.observe(self.root / "LOCK"))
        self.assertEqual(io.observe(self.tool), BIN)

    def test_missing_claim(self) -> None:
        """Reconciliation cannot create a missing claim."""
        with self.assertRaises(ValueError):
            OPS["reconcile_once"](self.tx)
        self.assertIsNone(io.observe(self.root / "LOCK"))


def main() -> int:
    """Run private offline fixtures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OperatorContract)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("ENTRYPOINT_OPERATOR_NATIVE=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
