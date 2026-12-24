#!/usr/bin/env python3
"""Testable receipt-v2 transaction engine; production writes are disabled.

This module never contacts the device or changes the accepted release.
A reviewed production approval gate must be implemented separately.
"""

import argparse
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from loguru import logger

PRODUCTION = Path("/root/config/ukraine-status-panel").resolve()
RELEASE = "artifacts/0.115.415-region-temperature"
TARGETS = (
    RELEASE + "/hardware/hardware-accepted-v2-receipt.json",
    RELEASE + "/frozen-manifest.json",
    ".work-state/firmware-progress.json",
    ".work-state/CURRENT",
    ".work-state/OWNER.json",
    ".work-state/actions.log",
)
TXNS = "artifacts/release-reconciliation-20261105-r1/txns"
LOCK = ".work-state/receipt-v2-accept.lock"


def digest(blob):
    """Return the SHA256 value of an exact byte string."""
    return sha256(blob).hexdigest()


def sync_folder(folder):
    """Persist directory entry changes on the local Linux filesystem."""
    handle = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def safe_folder(root, relative):
    """Refuse any redirected ancestor, even when it points inside root."""
    base = Path(root).resolve()
    requested = Path(relative)
    if requested.is_absolute() or ".." in requested.parts:
        raise ValueError(f"Unsafe transaction directory: {relative}")
    folder = base
    for part in requested.parts:
        folder = folder / part
        if folder.is_symlink():
            raise ValueError(f"Symbolic transaction ancestor: {folder}")
    if not folder.resolve().is_relative_to(base):
        raise ValueError(f"Transaction directory escapes root: {relative}")
    return folder


def durable_tree(root, relative):
    """Create and sync every new directory ancestor before writing proofs."""
    current = root
    for component in Path(relative).parts:
        current = current / component
        if current.is_symlink():
            raise ValueError(f"Symbolic directory not permitted: {current}")
        if not current.exists():
            current.mkdir(mode=0o700)
            sync_folder(current.parent)
        elif not current.is_dir():
            raise ValueError(f"Transaction parent is not a directory: {current}")
    return current


def safe_file(root, name):
    """Require an approved file with no symbolic link in its ancestors."""
    if name not in TARGETS:
        raise ValueError(f"Unapproved target: {name}")
    parent = safe_folder(root, Path(name).parent)
    path = parent / Path(name).name
    if path.is_symlink() or not parent.is_dir():
        raise ValueError(f"Unsafe target path: {name}")
    return path


def read_file(path):
    """Read only ordinary files and preserve the absence of a new receipt."""
    if path.is_symlink():
        raise ValueError(f"Symbolic link prohibited: {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    return path.read_bytes()


def write_exclusive(path, blob):
    """Persist a new backup or proposed file without overwriting old proof."""
    with path.open("xb") as stream:
        stream.write(blob)
        stream.flush()
        os.fsync(stream.fileno())
    sync_folder(path.parent)


def atomic_write(path, blob, mode=0o644):
    """Replace one file atomically and persist its directory entry."""
    handle, name = tempfile.mkstemp(prefix=".receipt-v2-", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        sync_folder(path.parent)
    finally:
        if tmp.exists():
            tmp.unlink()


def store_json(path, data):
    """Write and synchronize the transaction journal."""
    encoded = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
    atomic_write(path, encoded, 0o600)


def fixture_guard(root):
    """Never write to the production project in the current implementation."""
    root = root.resolve()
    if root == PRODUCTION or root.is_relative_to(PRODUCTION):
        raise ValueError("Production acceptance is not enabled")
    if root.parent != Path(tempfile.gettempdir()).resolve():
        raise ValueError("Only direct children of the temporary directory are safe")
    if not root.name.startswith("usp-receipt-v2-"):
        raise ValueError("Only explicit disposable fixture roots are supported")
    return root


@contextmanager
def locked(root):
    """Take an exclusive, nonblocking cross-process acceptance lock."""
    path = root / LOCK
    safe_folder(root, ".work-state").mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Unsafe acceptance lock")
    with path.open("a+b") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another acceptance transaction holds the lock") from error
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def verify_before(root, desired):
    """Require all six targets, with no unexplained state differences."""
    if set(desired) != set(TARGETS):
        raise ValueError("Transaction must provide exactly six targets")
    before = {}
    for name in TARGETS:
        before[name] = read_file(safe_file(root, name))
        if not isinstance(desired[name], bytes):
            raise ValueError(f"Proposed file must contain bytes: {name}")
    if all(before[name] == desired[name] for name in TARGETS):
        return None
    return before


def prepare(root, txid, before, desired, authorization=None):
    """Create a synchronized snapshot and optional signed authorization IDs."""
    if not txid.isascii() or not txid.replace("-", "").isalnum():
        raise ValueError("Unsafe transaction identifier")
    parent = durable_tree(root, TXNS)
    folder = safe_folder(root, TXNS + "/" + txid)
    folder.mkdir(mode=0o700, exist_ok=False)
    sync_folder(parent)
    entries = {}
    for index, name in enumerate(TARGETS):
        old, new = before[name], desired[name]
        if old is not None:
            write_exclusive(folder / f"before-{index}", old)
        write_exclusive(folder / f"after-{index}", new)
        entries[name] = {
            "index": index, "old_sha256": None if old is None else digest(old),
            "new_sha256": digest(new), "was_present": old is not None,
        }
    record = {"status": "PREPARED", "entries": entries}
    if authorization is not None:
        record["authorization"] = authorization
    store_json(folder / "journal.json", record)
    return folder


def saved_bytes(folder, meta, prefix):
    """Verify that a stored backup still matches the journal hash."""
    key = "old_sha256" if prefix == "before" else "new_sha256"
    value = meta[key]
    if value is None:
        return None
    data = read_file(folder / f"{prefix}-{meta['index']}")
    if data is None or digest(data) != value:
        raise ValueError(f"Transaction {prefix} hash mismatch")
    return data


def inspect(root, folder):
    """Validate journal structure and reject changed evidence content."""
    record = json.loads((folder / "journal.json").read_text())
    if set(record.get("entries", {})) != set(TARGETS):
        raise ValueError("Transaction journal file set is incomplete")
    for name, entry in record["entries"].items():
        original = saved_bytes(folder, entry, "before")
        proposed = saved_bytes(folder, entry, "after")
        current = read_file(safe_file(root, name))
        if current not in (original, proposed):
            raise ValueError(f"Concurrent file change prevents recovery: {name}")
    return record


def restore(root, folder):
    """Restore original files regardless of a possibly stale journal."""
    record = inspect(root, folder)
    if record["status"] == "COMMITTED":
        if all(read_file(root / name) == saved_bytes(
            folder, entry, "after") for name, entry in record["entries"].items()
        ):
            return "NO_CHANGE"
        raise ValueError("Committed transaction differs from recorded result")
    if record["status"] not in ("PREPARED", "COMMITTING", "RECOVERED"):
        raise ValueError("Unexpected transaction state")
    if record["status"] == "RECOVERED" and all(
        read_file(root / name) == saved_bytes(folder, entry, "before")
        for name, entry in record["entries"].items()
    ):
        return "NO_CHANGE"
    for name in reversed(TARGETS):
        path = safe_file(root, name)
        old = saved_bytes(folder, record["entries"][name], "before")
        if old is None:
            if path.exists():
                path.unlink()
                sync_folder(path.parent)
        elif read_file(path) != old:
            atomic_write(path, old)
    record["status"] = "RECOVERED"
    store_json(folder / "journal.json", record)
    return "RECOVERED"


def unchanged_original(root, folder, name, entry):
    """Reject another writer's update before replacing any target file."""
    expected = saved_bytes(folder, entry, "before")
    actual = read_file(safe_file(root, name))
    if actual != expected:
        raise ValueError(f"Source changed after snapshot: {name}")


def validate_precommit(root, folder, record):
    """Require all six targets to match their durable original backups."""
    if set(record.get("entries", {})) != set(TARGETS):
        raise ValueError("Transaction snapshot does not cover six files")
    for name, entry in record["entries"].items():
        unchanged_original(root, folder, name, entry)


def commit_steps(root, folder, after, fail_after=None, crash_after=None):
    """Commit each target; a simulated crash leaves recovery to next run."""
    record = json.loads((folder / "journal.json").read_text())
    validate_precommit(root, folder, record)
    record["status"] = "COMMITTING"
    store_json(folder / "journal.json", record)
    for index, name in enumerate(TARGETS, 1):
        unchanged_original(root, folder, name, record["entries"][name])
        atomic_write(safe_file(root, name), after[name])
        if crash_after == index:
            raise KeyboardInterrupt("Simulated abrupt interruption")
        if fail_after == index:
            raise OSError("Simulated partial commit")
    return record


def require_clean_transactions(root):
    """Block new work when any earlier transaction may need recovery."""
    parent = safe_folder(root, TXNS)
    if not parent.exists():
        return
    for folder in parent.iterdir():
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError("Unexpected transaction folder")
        journal = folder / "journal.json"
        if not journal.is_file() or journal.is_symlink():
            raise ValueError("Unsafe or incomplete transaction journal")
        record = inspect(root, folder)
        status = record.get("status")
        if status not in ("COMMITTED", "RECOVERED"):
            raise ValueError("Another transaction requires recovery")
        label = "after" if status == "COMMITTED" else "before"
        for name, entry in record["entries"].items():
            correct = saved_bytes(folder, entry, label)
            actual = read_file(safe_file(root, name))
            if actual != correct:
                raise ValueError(
                    f"Completed transaction differs from actual file: {name}"
                )


def commit(root, after, txid, fail_after=None, crash_after=None, postcheck=None):
    """Run only a fixture transaction, rolling back ordinary failures."""
    root = fixture_guard(Path(root))
    with locked(root):
        require_clean_transactions(root)
        original = verify_before(root, after)
        if original is None:
            return "NO_CHANGE"
        if (root / TXNS / txid).exists():
            raise ValueError("Transaction ID already exists")
        folder = prepare(root, txid, original, after)
        try:
            record = commit_steps(root, folder, after, fail_after, crash_after)
            if postcheck is not None:
                postcheck(root)
            record["status"] = "COMMITTED"
            store_json(folder / "journal.json", record)
        except Exception:
            restore(root, folder)
            raise
        return "COMMITTED"


def recover(root, txid):
    """Recover a stopped transaction under the same cross-process lock."""
    root = fixture_guard(Path(root))
    with locked(root):
        folder = safe_folder(root, TXNS + "/" + txid)
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError("Transaction journal not found")
        return restore(root, folder)


def main():
    """Provide instructions; no release write command is exposed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    logger.info("RECEIPT_V2_ENGINE=FIXTURE_ONLY production_apply=false")


if __name__ == "__main__":
    main()
