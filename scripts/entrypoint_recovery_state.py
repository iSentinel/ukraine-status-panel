"""Plan-bound recovery state machine for private, cooperative fixtures."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import entrypoint_recovery_io as io

State = tuple[bytes, int] | None
PHASES = ("PREPARED", "ROLLBACK", "COMMITTED", "ROLLED_BACK")


@dataclass(frozen=True)
class Change:
    """One relative path and its exact before/after identities."""

    path: Path
    before: State
    after: tuple[bytes, int]


def identity(value: State) -> list | None:
    """Represent content identity and mode without storing raw payloads."""
    if value is None:
        return None
    return [hashlib.sha256(value[0]).hexdigest(), len(value[0]), value[1]]


def plan_identity(rows: tuple[Change, ...]) -> str:
    """Bind ordering, names and both file identities."""
    data = [[str(r.path), identity(r.before), identity(r.after)]
            for r in rows]
    return hashlib.sha256(json.dumps(data, separators=(",", ":"))
                          .encode()).hexdigest()


def require(condition: bool) -> None:
    """Reject unknown state under normal and optimized Python."""
    if not condition:
        raise ValueError("Recovery contract rejected")


class Recovery:
    """State machine for a caller-owned private fixture, not an installer."""

    def __init__(self, root: Path, rows: tuple[Change, ...]) -> None:
        """Validate immutable plan and canonical private root."""
        require(root.is_absolute() and root.resolve() == root)
        require(root.is_dir() and root.stat().st_mode & 0o077 == 0)
        require(0 < len(rows) <= 256)
        names = {r.path for r in rows}
        require(len(names) == len(rows))
        for row in rows:
            require(not row.path.is_absolute() and len(row.path.parts) >= 2)
            require(all(not p.startswith(".") for p in row.path.parts))
            require(row.path.parts[0] in ("bin", "lib"))
            io.validate_path(root / row.path)
            for value in (row.before, row.after):
                if value is not None:
                    require(len(value[0]) <= io.MAX_BYTES)
                    require(0 <= value[1] <= 0o777)
        self.root = root
        self.rows = rows
        self.pin = plan_identity(rows)

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Acquire an existing cooperative lock without waiting."""
        require(self.root.resolve() == self.root)
        path = self.root / "LOCK"
        require(io.observe(path) == (b"", 0o600))
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def marker(self, phase: str) -> tuple[bytes, int]:
        """Generate a plan-bound phase marker."""
        require(phase in PHASES)
        payload = json.dumps({"plan": self.pin, "phase": phase},
                             sort_keys=True).encode() + b"\n"
        return payload, 0o600

    def phases(self) -> set[str]:
        """Read durable phases and reject unresolved marker stages."""
        result = set()
        for phase in PHASES:
            path = self.root / phase
            value = io.observe(path)
            require(io.observe(io.staged_path(path)) is None)
            require(value in (None, self.marker(phase)))
            if value is not None:
                result.add(phase)
        allowed = (set(), {"PREPARED"}, {"PREPARED", "COMMITTED"},
                   {"PREPARED", "ROLLBACK"},
                   {"PREPARED", "ROLLBACK", "ROLLED_BACK"})
        require(result in allowed)
        return result

    def pending_marker(self) -> tuple[set[str], str | None]:
        """Admit one exact stage and validate its phase ordering."""
        visible: set[str] = set()
        pending: list[str] = []
        for phase in PHASES:
            path = self.root / phase
            value = io.observe(path)
            stage = io.observe(io.staged_path(path))
            require(value in (None, self.marker(phase)))
            require(stage in (None, self.marker(phase)))
            if value is not None:
                visible.add(phase)
            if stage is not None:
                pending.append(phase)
        require(len(pending) <= 1)
        if not pending:
            return self.phases(), None
        phase = pending[0]
        predecessors = {
            "PREPARED": set(), "COMMITTED": {"PREPARED"},
            "ROLLBACK": {"PREPARED"},
            "ROLLED_BACK": {"PREPARED", "ROLLBACK"},
        }[phase]
        require(visible - {phase} == predecessors)
        return visible, phase

    def validate_pending(self, phase: str) -> None:
        """Check every target before publishing an interrupted marker."""
        if phase in ("PREPARED", "ROLLED_BACK"):
            self.verify(False)
        elif phase == "COMMITTED":
            self.verify(True)
        else:
            self.inspect(False)

    def complete_marker(self, phase: str) -> None:
        """Synchronize exact staged bytes before completing publication."""
        path = self.root / phase
        temp = io.staged_path(path)
        expected = self.marker(phase)
        require(io.observe(temp) == expected)
        fd = os.open(temp, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        require(io.observe(temp) == expected)
        current = io.observe(path)
        require(current in (None, expected))
        if current is None:
            os.link(temp, path)
        try:
            io.sync_directory(self.root)
            temp.unlink()
            io.sync_directory(self.root)
        except OSError as exc:
            raise io.PublicationUncertain("Verify marker state") from exc

    def reconcile_markers(self) -> set[str]:
        """Resolve one known marker only after whole-plan validation."""
        visible, pending = self.pending_marker()
        if pending is not None:
            self.validate_pending(pending)
            self.complete_marker(pending)
            visible = self.phases()
        return visible

    def mark(self, phase: str) -> None:
        """Publish a new phase exclusively."""
        io.publish(self.root / phase, None, self.marker(phase))

    def verify(self, after: bool) -> None:
        """Require all files and stages to match a terminal state."""
        for row in self.rows:
            path = self.root / row.path
            io.validate_path(path)
            require(io.observe(path) == (row.after if after else row.before))
            require(io.observe(io.staged_path(path)) is None)

    def inspect(self, rollback: bool) -> None:
        """Reject the entire transaction if any state is unknown."""
        for row in self.rows:
            path = self.root / row.path
            io.validate_path(path)
            require(io.observe(path) in (row.before, row.after))
            stage = io.observe(io.staged_path(path))
            allowed = (None, row.after, row.before) if rollback else (
                None, row.after)
            require(stage in allowed)

    def apply(self) -> None:
        """Publish a fresh plan once; leave errors for explicit recovery."""
        with self.locked():
            require(not self.phases())
            self.verify(False)
            self.mark("PREPARED")
            for row in self.rows:
                io.publish(self.root / row.path, row.before, row.after)
            self.verify(True)
            self.mark("COMMITTED")

    def restore_row(self, row: Change) -> None:
        """Reconcile a known forward or rollback stage and restore."""
        path = self.root / row.path
        stage = io.observe(io.staged_path(path))
        if stage == row.before and stage is not None:
            io.reconcile_stage(path, row.after, stage)
        else:
            io.reconcile_stage(path, row.before, row.after)
        current = io.observe(path)
        if current == row.before:
            return
        require(current == row.after)
        if row.before is None:
            path.unlink()
            io.sync_directory(path.parent)
        else:
            io.publish(path, row.after, row.before)

    def recover(self) -> str:
        """Rollback only known incomplete states, or verify terminal replay."""
        with self.locked():
            phases = self.reconcile_markers()
            require("PREPARED" in phases)
            if "COMMITTED" in phases:
                self.verify(True)
                io.sync_directory(self.root)
                return "COMMITTED"
            if "ROLLED_BACK" in phases:
                self.verify(False)
                io.sync_directory(self.root)
                return "ROLLED_BACK"
            rollback = "ROLLBACK" in phases
            self.inspect(rollback)
            if not rollback:
                self.mark("ROLLBACK")
            # Reestablish durability of visible intent after an uncertain sync.
            io.sync_directory(self.root)
            for row in reversed(self.rows):
                self.restore_row(row)
            self.verify(False)
            self.mark("ROLLED_BACK")
            return "ROLLED_BACK"
