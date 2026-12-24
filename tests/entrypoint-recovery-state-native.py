#!/usr/bin/env python3
"""Offline entrypoint transaction state-machine regression."""
import argparse
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import entrypoint_recovery_io as io  # noqa: E402
from entrypoint_recovery_state import Change, Recovery  # noqa: E402

OLD = (b"original record", 0o600)
NEW = (b"updated record", 0o600)
BIN = (b"new executable", 0o700)


class RecoveryState(unittest.TestCase):
    """Test journal transitions using disposable private directories."""

    def setUp(self) -> None:
        """Prepare two independent file transitions and a lock."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "bin").mkdir()
        (self.root / "lib").mkdir()
        self.bin = self.root / "bin/tool"
        self.record = self.root / "lib/RECORD"
        io.publish(self.record, None, OLD)
        io.publish(self.root / "LOCK", None, (b"", 0o600))
        self.rows = (Change(Path("bin/tool"), None, BIN),
                     Change(Path("lib/RECORD"), OLD, NEW))
        self.tx = Recovery(self.root, self.rows)

    def partial(self) -> None:
        """Create a known incomplete forward transaction."""
        self.tx.mark("PREPARED")
        io.publish(self.bin, None, BIN)
        io.publish(self.record, OLD, NEW)

    def restored(self) -> None:
        """Check exact initial content and terminal recovery replay."""
        self.assertIsNone(io.observe(self.bin))
        self.assertEqual(io.observe(self.record), OLD)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")

    def test_commit_replay(self) -> None:
        """Do not roll back a committed transaction or apply it twice."""
        self.tx.apply()
        self.assertEqual(self.tx.recover(), "COMMITTED")
        with self.assertRaises(ValueError):
            self.tx.apply()

    def test_forward_stage(self) -> None:
        """Recover an exact forward stage before publication."""
        self.tx.mark("PREPARED")
        io.stage(io.staged_path(self.bin), *BIN)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_rollback_stage(self) -> None:
        """Recover a rollback stage written before replacement."""
        self.partial()
        self.tx.mark("ROLLBACK")
        io.stage(io.staged_path(self.record), *OLD)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_rollback_directory_fault(self) -> None:
        """Reconcile a completed replacement with uncertain sync."""
        self.partial()
        self.tx.mark("ROLLBACK")
        original = io.sync_directory

        def fault(path: Path) -> None:
            """Fail once the record has been restored."""
            if io.observe(self.record) == OLD:
                raise OSError("injected directory sync")
            original(path)

        with patch.object(io, "sync_directory", side_effect=fault):
            with self.assertRaises(io.PublicationUncertain):
                self.tx.recover()
        self.assertEqual(io.observe(self.record), OLD)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_rollback_file_fault(self) -> None:
        """Reconcile a completed stage with failed file sync."""
        self.partial()
        self.tx.mark("ROLLBACK")
        original = io.os.fsync

        def fault(fd: int) -> None:
            """Fail only at the regular rollback stage descriptor."""
            if Path(f"/proc/self/fd/{fd}").resolve() == io.staged_path(
                    self.record):
                raise OSError("injected file sync")
            original(fd)

        with patch.object(io.os, "fsync", side_effect=fault):
            with self.assertRaises(OSError):
                self.tx.recover()
        self.assertEqual(io.observe(self.record), NEW)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_rollback_intent_sync(self) -> None:
        """Do not touch targets until a visible rollback intent is synced."""
        self.partial()
        original = io.sync_directory

        def fault(path: Path) -> None:
            """Fail synchronization of the journal directory."""
            if path == self.root:
                raise OSError("injected intent sync")
            original(path)

        with patch.object(io, "sync_directory", side_effect=fault):
            with self.assertRaises(io.PublicationUncertain):
                self.tx.recover()
            self.assertIsNotNone(io.observe(self.root / "ROLLBACK"))
            with self.assertRaises(OSError):
                self.tx.recover()
            self.assertEqual(io.observe(self.bin), BIN)
            self.assertEqual(io.observe(self.record), NEW)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_changed_ancestor(self) -> None:
        """Reject a replaced ancestor before restoring another row."""
        self.partial()
        original = self.root / "lib"
        moved = self.root / "moved"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertEqual(io.observe(self.bin), BIN)
        self.assertEqual(io.observe(moved / "RECORD"), NEW)

    def test_unknown_stage(self) -> None:
        """Refuse an unknown stage before mutating other rows."""
        self.partial()
        self.tx.mark("ROLLBACK")
        io.stage(io.staged_path(self.bin), b"foreign", 0o700)
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertEqual(io.observe(self.record), NEW)
        self.assertEqual(io.observe(self.bin), BIN)

    def test_unadmitted_rollback_stage(self) -> None:
        """A before-image stage without rollback intent is a conflict."""
        self.partial()
        io.stage(io.staged_path(self.record), *OLD)
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertIsNone(io.observe(self.root / "ROLLBACK"))

    def test_marker_stage(self) -> None:
        """Unknown phase publication requires explicit review."""
        self.partial()
        io.stage(io.staged_path(self.root / "ROLLBACK"), b"partial", 0o600)
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertEqual(io.observe(self.record), NEW)

    def test_prepared_stage(self) -> None:
        """Finish exact intent then roll back without applying the plan."""
        io.stage(io.staged_path(self.root / "PREPARED"),
                 *self.tx.marker("PREPARED"))
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_commit_stage(self) -> None:
        """Finish a staged commit only when all targets match."""
        self.partial()
        io.stage(io.staged_path(self.root / "COMMITTED"),
                 *self.tx.marker("COMMITTED"))
        self.assertEqual(self.tx.recover(), "COMMITTED")
        self.assertEqual(io.observe(self.record), NEW)

    def test_linked_commit_stage(self) -> None:
        """Reconcile a commit marker linked before stage removal."""
        self.partial()
        path = self.root / "COMMITTED"
        temp = io.staged_path(path)
        io.stage(temp, *self.tx.marker("COMMITTED"))
        os.link(temp, path)
        self.assertEqual(self.tx.recover(), "COMMITTED")
        self.assertFalse(temp.exists())

    def test_commit_stage_wrong_state(self) -> None:
        """Never commit a partially applied plan."""
        self.tx.mark("PREPARED")
        temp = io.staged_path(self.root / "COMMITTED")
        io.stage(temp, *self.tx.marker("COMMITTED"))
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertIsNone(io.observe(self.root / "COMMITTED"))
        self.assertIsNotNone(io.observe(temp))

    def test_rollback_marker_stage(self) -> None:
        """Complete known rollback intent before restoring any target."""
        self.partial()
        io.stage(io.staged_path(self.root / "ROLLBACK"),
                 *self.tx.marker("ROLLBACK"))
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_rolled_back_stage(self) -> None:
        """Complete a terminal rollback marker with verified originals."""
        self.tx.mark("PREPARED")
        self.tx.mark("ROLLBACK")
        io.stage(io.staged_path(self.root / "ROLLED_BACK"),
                 *self.tx.marker("ROLLED_BACK"))
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()

    def test_multiple_marker_stages(self) -> None:
        """Refuse contradictory stage intentions without mutation."""
        self.partial()
        for phase in ("ROLLBACK", "COMMITTED"):
            io.stage(io.staged_path(self.root / phase),
                     *self.tx.marker(phase))
        with self.assertRaises(ValueError):
            self.tx.recover()
        self.assertEqual(io.observe(self.record), NEW)
        self.assertIsNone(io.observe(self.root / "ROLLBACK"))

    def test_marker_sync_fault(self) -> None:
        """A failed marker stage fsync never publishes commit."""
        self.partial()
        temp = io.staged_path(self.root / "COMMITTED")
        io.stage(temp, *self.tx.marker("COMMITTED"))
        with patch.object(io.os, "fsync", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.tx.recover()
        self.assertIsNone(io.observe(self.root / "COMMITTED"))
        self.assertEqual(self.tx.recover(), "COMMITTED")

    def test_terminal_sync_fault(self) -> None:
        """A visible terminal phase must survive explicit resync."""
        self.tx.apply()
        with patch.object(io, "sync_directory", side_effect=OSError("fault")):
            with self.assertRaises(OSError):
                self.tx.recover()
        self.assertEqual(self.tx.recover(), "COMMITTED")

    def admission(self) -> str:
        """Run read-only admission against the test fixture."""
        script = Path(__file__).resolve().parents[1] / "scripts"
        check = runpy.run_path(str(script / "check-entrypoint-recovery478.py"))
        return check["verify_preflight"](self.root, self.rows)

    def test_admission_read_only(self) -> None:
        """Admit a fresh fixture without creating markers or a lock."""
        (self.root / "LOCK").unlink()
        self.assertEqual(self.admission(), self.tx.pin)
        self.assertIsNone(io.observe(self.root / "LOCK"))
        self.assertIsNone(io.observe(self.bin))
        self.assertEqual(io.observe(self.record), OLD)

    def test_admission_target_conflict(self) -> None:
        """Reject existing executable bytes without changing them."""
        (self.root / "LOCK").unlink()
        io.publish(self.bin, None, BIN)
        with self.assertRaises(ValueError):
            self.admission()
        self.assertEqual(io.observe(self.bin), BIN)

    def test_admission_marker_conflict(self) -> None:
        """Reject a visible or staged transaction marker."""
        (self.root / "LOCK").unlink()
        io.stage(io.staged_path(self.root / "PREPARED"),
                 *self.tx.marker("PREPARED"))
        with self.assertRaises(ValueError):
            self.admission()
        self.assertIsNone(io.observe(self.bin))

    def test_plan_binding(self) -> None:
        """Refuse a different plan even with the same destination names."""
        self.partial()
        wrong = Recovery(self.root, (self.rows[1], self.rows[0]))
        with self.assertRaises(ValueError):
            wrong.recover()

    def test_path_and_lock(self) -> None:
        """Refuse traversal and concurrent cooperative access."""
        with self.assertRaises(ValueError):
            Recovery(self.root, (Change(Path("bin/../LOCK"), None, BIN),))
        with self.tx.locked():
            with self.assertRaises(BlockingIOError):
                self.tx.apply()

    def test_process_exit(self) -> None:
        """Resume after a real process exits with rollback intent."""
        self.partial()
        pid = os.fork()
        if pid == 0:
            self.tx.mark("ROLLBACK")
            io.stage(io.staged_path(self.record), *OLD)
            os._exit(97)
        _, status = os.waitpid(pid, 0)
        self.assertEqual(os.waitstatus_to_exitcode(status), 97)
        self.assertEqual(self.tx.recover(), "ROLLED_BACK")
        self.restored()


def main() -> int:
    """Run offline fixtures only."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RecoveryState)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    logger.info("ENTRYPOINT_RECOVERY_STATE=PASS cases={}", result.testsRun)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
