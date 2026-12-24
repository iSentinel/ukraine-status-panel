#!/usr/bin/env python3
"""Test genuine SIGKILL and new-process recovery in disposable V2 trees."""
import argparse
import importlib.util
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
PYTHON = "/root/config/.qa-venv/bin/python3"
STARTUP = ROOT / "scripts/receipt_v2_startup_recovery.py"


def engine():
    """Load the fixture-only transaction library."""
    spec = importlib.util.spec_from_file_location(
        "usp_sigkill", ROOT / "scripts/receipt_v2_atomic.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def contents(tool, root):
    """Initialize six targets with known original and new bytes."""
    original, proposed = {}, {}
    for i, name in enumerate(tool.TARGETS):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        before = None if i == 0 else f"BEFORE-{i}".encode()
        if before is not None:
            target.write_bytes(before)
        original[name], proposed[name] = before, f"AFTER-{i}".encode()
    return original, proposed


def invoke(args):
    """Start another independent, bounded Python process."""
    return subprocess.run(
        [PYTHON, "-B", *map(str, args)], cwd=ROOT, capture_output=True,
        text=True, check=False, timeout=30, start_new_session=True)


def child(root, number):
    """Terminate this child immediately after a durable target replacement."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    tool = engine()
    root = tool.fixture_guard(root)
    proposed = {name: f"AFTER-{i}".encode()
                for i, name in enumerate(tool.TARGETS)}
    original_write, seen = tool.atomic_write, [0]
    targets = {root / name for name in tool.TARGETS}

    def replace(target, blob, mode=0o644):
        original_write(target, blob, mode)
        if target in targets:
            seen[0] += 1
            if seen[0] == number:
                os.kill(os.getpid(), signal.SIGKILL)

    tool.atomic_write = replace
    tool.commit(root, proposed, "killed")
    raise AssertionError("The child was not killed")


def recover(root):
    """Verify fresh interpreter inspection, recovery and idempotency."""
    args = [STARTUP, "--root", root]
    assert invoke(args).returncode == 2
    assert invoke([*args, "--recover-fixture"]).returncode == 0
    assert invoke(args).returncode == 0
    assert invoke([*args, "--recover-fixture"]).returncode == 0


def exercise(tool):
    """Verify six independent process kills with exact byte restoration."""
    for index in range(1, 7):
        with TemporaryDirectory(prefix="usp-receipt-v2-killed-") as name:
            root = Path(name)
            original, _ = contents(tool, root)
            command = [__file__, "--child", "--root", root, "--step", index]
            result = invoke(command)
            assert result.returncode == -signal.SIGKILL, (
                index, result.returncode, result.stderr[-400:])
            recover(root)
            actual = {n: tool.read_file(root / n) for n in tool.TARGETS}
            assert actual == original, index


def main():
    """Test six killed fixture processes while preserving production bytes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--step", type=int)
    args = parser.parse_args()
    if args.child:
        if args.root is None or args.step not in range(1, 7):
            parser.error("Child needs a root and step in 1..6")
        child(args.root, args.step)
        return
    tool = engine()
    before = {n: tool.read_file(ROOT / n) for n in tool.TARGETS}
    exercise(tool)
    assert before == {n: tool.read_file(ROOT / n) for n in tool.TARGETS}
    logger.info("V2_REAL_SIGKILL=PASS killed=6 recovered=6 production_writes=0")


if __name__ == "__main__":
    main()

