#!/usr/bin/env python3
"""Single-attempt operator interface for the pinned ESPHome .478 repair."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import runpy
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from loguru import logger

import entrypoint_recovery_io as io
from entrypoint_recovery_state import Change, PHASES, Recovery, require

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path("/opt/esphome-2026.11.1")
PIN = "493d58cb51b6178e7aa5d2328c009981d5a8c7df31ba5f728dddd2fd23f5c4cc"
STATE_PIN = "c3e764ad36f72d21bbc1f72f7cd63af81d5f78b8973a470bff11cbe848605507"
MIN_FREE = 6 * 1024**3 + 256 * 1024**2
EMPTY_LOCK = (b"", 0o600)


def require_approval(value: str | None) -> None:
    """Require a separate explicit exact-plan operator decision."""
    require(value == PIN)


def claim_attempt(tx: Recovery) -> None:
    """Consume one attempt before any package file changes."""
    require(not tx.phases())
    tx.verify(False)
    path = tx.root / "LOCK"
    require(io.observe(io.staged_path(path)) is None)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.fsync(fd)
    finally:
        os.close(fd)
    io.sync_directory(tx.root)


def execute_once(tx: Recovery) -> str:
    """Apply once, leaving the durable claim intact on any error."""
    claim_attempt(tx)
    tx.apply()
    return "COMMITTED"


def reconcile_once(tx: Recovery) -> str:
    """Reconcile a claimed attempt, never start a new application."""
    with tx.locked():
        require(io.observe(io.staged_path(tx.root / "LOCK")) is None)
        visible, pending = tx.pending_marker()
        if not visible and pending is None:
            tx.verify(False)
            io.sync_directory(tx.root)
            return "NOT_STARTED_ATTEMPT_CONSUMED"
    return tx.recover()


@contextmanager
def build_lock() -> Iterator[None]:
    """Hold the same cooperative lock used by production and codegen."""
    path = ROOT / ".work-state/production-build.lock"
    require(path.parent.resolve() == path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode))
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def idle_candidate() -> None:
    """Reject recorded jobs or observed candidate/compiler processes."""
    progress = io.observe(ROOT / ".work-state/firmware-progress.json")
    require(progress is not None)
    require(json.loads(progress[0]).get("active_jobs") == [])
    prefix = os.fsencode(TARGET) + b"/"
    tools = {"ninja", "cmake", "cc1", "cc1plus", "ccache", "make"}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            name = (proc / "comm").read_text().strip()
            with (proc / "cmdline").open("rb") as stream:
                args = stream.read(1024 * 1024 + 1)
        except (FileNotFoundError, ProcessLookupError):
            continue
        require(len(args) <= 1024 * 1024)
        require(name not in tools and not name.startswith("xtensa-"))
        require(not any(arg.startswith(prefix) for arg in args.split(b"\0")))


def load_transaction() -> Recovery:
    """Bind the fixed candidate target to the previously reviewed plan."""
    source = runpy.run_path(str(ROOT / "scripts/check-entrypoint-recovery478.py"))
    rows: tuple[Change, ...] = source["load_plan"]()
    require(TARGET.stat().st_uid == 0)
    tx = Recovery(TARGET, rows)
    require(tx.pin == STATE_PIN)
    return tx


def check_only(tx: Recovery) -> str:
    """Verify the initial state and available space without claiming."""
    require(shutil.disk_usage(TARGET).free >= MIN_FREE)
    require(not tx.phases())
    require(io.observe(tx.root / "LOCK") is None)
    require(io.observe(io.staged_path(tx.root / "LOCK")) is None)
    tx.verify(False)
    return "READY_FOR_EXPLICIT_APPROVAL"


def main() -> int:
    """Default to read-only; never retry a failed mutation automatically."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-only", action="store_true")
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--reconcile", action="store_true")
    parser.add_argument("--approve-plan", help="Exact approved plan SHA256")
    args = parser.parse_args()
    try:
        if args.apply or args.reconcile:
            require_approval(args.approve_plan)
        with build_lock():
            idle_candidate()
            tx = load_transaction()
            if args.apply:
                check_only(tx)
                status = execute_once(tx)
            elif args.reconcile:
                status = reconcile_once(tx)
            else:
                status = check_only(tx)
    except (OSError, ValueError, KeyError, RuntimeError, TypeError):
        logger.error("ENTRYPOINT_OPERATOR=BLOCKED_OR_UNCERTAIN")
        return 2
    print(json.dumps({"schema": "usp-entrypoint-operator-v1",
                      "status": status, "plan_sha256": PIN,
                      "state_plan_sha256": STATE_PIN,
                      "release_go": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
