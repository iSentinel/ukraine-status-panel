#!/usr/bin/env python3
"""Native one-shot codegen runner contract on private process fixtures."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import codegen478_runner as runner  # noqa: E402
import entrypoint_recovery_io as io  # noqa: E402

PIN = "a" * 64


def ready() -> None:
    """Accept a synthetic preflight."""


class RunnerTests(unittest.TestCase):
    """Test only scratch directories and short local child processes."""

    def setUp(self) -> None:
        """Set up a private fixture with an existing cooperative lock."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.lock = self.root / "lock"
        self.lock.touch(mode=0o600)
        self.attempt = runner.Attempt(self.root, self.lock, PIN)

    def run_child(self, source: str, timeout: float = 5,
                  limit: int = runner.MAX_LOG) -> str:
        """Run a bounded synthetic Python child with no shell."""
        return self.attempt.run(
            (sys.executable, "-B", "-c", source), {}, ready, timeout, limit)

    def test_success(self) -> None:
        """Success binds the raw log and prohibits another attempt."""
        self.assertEqual(self.attempt.inspect(), "READY")
        self.assertEqual(self.run_child("print('fixture')"), "EXIT_OK")
        self.assertEqual(self.attempt.inspect(), "EXIT_OK")
        self.assertEqual(io.observe(self.root / "raw.log"),
                         (b"fixture\n", 0o600))
        with self.assertRaises(ValueError):
            self.run_child("raise SystemExit(99)")

    def test_failure(self) -> None:
        """Nonzero child exit is terminal, not permission to retry."""
        self.assertEqual(self.run_child("raise SystemExit(7)"), "EXIT_FAILED")
        self.assertEqual(self.attempt.inspect(), "EXIT_FAILED")
        with self.assertRaises(ValueError):
            self.run_child("print('retry')")

    def test_timeout(self) -> None:
        """Timeout kills the process group and preserves uncertain intent."""
        with self.assertRaises(TimeoutError):
            self.run_child("import time; time.sleep(30)", timeout=0.2)
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")
        with self.assertRaises(ValueError):
            self.run_child("print('retry')")

    def test_log_bound(self) -> None:
        """Overlong output is not published as a successful result."""
        with self.assertRaises(ValueError):
            self.run_child("print('x'*100000)", limit=100)
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")
        self.assertLessEqual((self.root / "raw.log").stat().st_size, 100)

    def test_lock_contention(self) -> None:
        """Another holder of the lock prevents claiming."""
        with runner.locked(self.lock):
            with self.assertRaises(BlockingIOError):
                self.run_child("print('blocked')")
        self.assertEqual(self.attempt.inspect(), "READY")

    def test_preflight(self) -> None:
        """A failed preflight leaves no claim or raw log."""
        with patch.object(runner, "capture") as capture:
            with self.assertRaises(ValueError):
                self.attempt.run((), {}, self.reject, 5)
            capture.assert_not_called()
        self.assertEqual(self.attempt.inspect(), "READY")

    def reject(self) -> None:
        """Reject a synthetic changed-input condition."""
        raise ValueError("changed")

    def test_claim_interruption(self) -> None:
        """A failure after durable claim does not allow a new launch."""
        with patch.object(runner, "capture", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.run_child("print('not launched')")
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")
        self.assertIsNone(io.observe(self.root / "raw.log"))
        with self.assertRaises(ValueError):
            self.run_child("print('retry')")

    def test_claim_sync_failure(self) -> None:
        """A visible but unsynchronized claim is treated as uncertain."""
        with patch.object(io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.run_child("print('not launched')")
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")
        self.assertIsNone(io.observe(self.root / "raw.log"))

    def test_marker_stage(self) -> None:
        """An orphan stage or a wrong identity never becomes READY."""
        io.stage(io.staged_path(self.root / "INTENT"), b"partial", 0o600)
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")
        with self.assertRaises(ValueError):
            self.run_child("print('blocked')")

    def test_log_mutation(self) -> None:
        """Detect changes after a successful terminal receipt."""
        self.assertEqual(self.run_child("print('fixture')"), "EXIT_OK")
        (self.root / "raw.log").write_bytes(b"changed")
        self.assertEqual(self.attempt.inspect(), "UNCERTAIN")

    def test_wrong_pin(self) -> None:
        """A second plan cannot reuse the previous claim."""
        self.assertEqual(self.run_child("pass"), "EXIT_OK")
        other = runner.Attempt(self.root, self.lock, "b" * 64)
        self.assertEqual(other.inspect(), "UNCERTAIN")

    def test_private_path(self) -> None:
        """Reject an exposed directory and a symlinked lock."""
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            runner.Attempt(self.root, self.lock, PIN)
        self.root.chmod(0o700)
        link = self.root / "symlink"
        link.symlink_to(self.lock)
        with self.assertRaises(OSError):
            with runner.locked(link):
                self.fail("Symlink lock admitted")


def main() -> int:
    """Run native process fixtures."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RunnerTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("CODEGEN_RUNNER_NATIVE=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
