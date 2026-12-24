"""Bounded publication primitives for isolated entrypoint recovery fixtures."""
from __future__ import annotations

import os
import stat
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024


class PublicationUncertain(OSError):
    """A namespace change may have completed before synchronization failed."""


def observe(path: Path) -> tuple[bytes, int] | None:
    """Read one bounded regular file, or return explicit absence."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_BYTES:
            raise ValueError("Invalid recovery file")
        data = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(data) != before.st_size or
                before.st_mtime_ns != after.st_mtime_ns or
                before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("Recovery file changed")
    return data, stat.S_IMODE(before.st_mode)


def sync_directory(path: Path) -> None:
    """Synchronize a directory after publication or removal."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def staged_path(path: Path) -> Path:
    """Reserve a predictable sibling for recovery reconciliation."""
    return path.with_name("." + path.name + ".usp-recovery-stage")


def validate_path(path: Path) -> None:
    """Reject symlinked ancestors and noncanonical fixture paths."""
    if not path.is_absolute() or path.parent.resolve() != path.parent:
        raise ValueError("Noncanonical recovery path")
    if not path.parent.is_dir() or path.name.startswith("."):
        raise ValueError("Invalid recovery destination")


def stage(path: Path, data: bytes, mode: int) -> None:
    """Create a private stage without replacing an existing object."""
    if len(data) > MAX_BYTES or not 0 <= mode <= 0o777:
        raise ValueError("Invalid recovery payload")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())


def publish(path: Path, before: tuple[bytes, int] | None,
            after: tuple[bytes, int]) -> None:
    """Publish a known transition; retain uncertain stages for review."""
    validate_path(path)
    temp = staged_path(path)
    if observe(path) != before or observe(temp) is not None:
        raise ValueError("Recovery state conflict")
    stage(temp, *after)
    if observe(path) != before or observe(temp) != after:
        raise ValueError("Recovery state changed")
    # A failure after a namespace change is never a retry instruction.
    if before is None:
        os.link(temp, path)
    else:
        os.replace(temp, path)
    try:
        if before is None:
            temp.unlink()
        sync_directory(path.parent)
    except OSError as exc:
        raise PublicationUncertain("Verify recovery state") from exc


def reconcile_stage(path: Path, before: tuple[bytes, int] | None,
                    after: tuple[bytes, int]) -> str:
    """Remove only an exact known stage after checking the target state."""
    validate_path(path)
    temp = staged_path(path)
    current, staged = observe(path), observe(temp)
    if current not in (before, after) or staged not in (None, after):
        raise ValueError("Unknown recovery state")
    if staged is not None:
        temp.unlink()
    # Retry directory synchronization even if a previous unlink succeeded.
    sync_directory(path.parent)
    return "AFTER" if current == after else "BEFORE"
