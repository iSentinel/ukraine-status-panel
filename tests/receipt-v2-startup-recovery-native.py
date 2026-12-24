#!/usr/bin/env python3
"""Recheck V2 crash recovery in a fresh Python process, using fixtures only."""

import argparse
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path("/root/config/ukraine-status-panel")
SCRIPT = ROOT / "scripts/receipt_v2_startup_recovery.py"
PYTHON = "/root/config/.qa-venv/bin/python3"


def engine():
    """Load the reviewed, fixture-only transaction engine."""
    target = ROOT / "scripts/receipt_v2_atomic.py"
    spec = importlib.util.spec_from_file_location("usp_boot_fixtures", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def files(tool, root):
    """Create original and replacement bytes for exactly six files."""
    before, after = {}, {}
    for number, name in enumerate(tool.TARGETS):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        original = None if number == 0 else f"ORIGINAL-{number}".encode()
        if original is not None:
            path.write_bytes(original)
        before[name], after[name] = original, f"REPLACEMENT-{number}".encode()
    return before, after


def snapshot(tool, root):
    """Read exact current bytes, including absent receipt records."""
    return {name: tool.read_file(root / name) for name in tool.TARGETS}


def run(root, recover=False):
    """Invoke startup recovery in a new bounded Python interpreter."""
    cmd = [PYTHON, "-B", str(SCRIPT), "--root", str(root)]
    if recover:
        cmd.append("--recover-fixture")
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          check=False, timeout=25)


def interrupted_starts(tool):
    """Restore each of six interrupted transaction positions."""
    for position in range(1, 7):
        with TemporaryDirectory(prefix="usp-receipt-v2-boot-") as directory:
            root = Path(directory)
            old, new = files(tool, root)
            try:
                tool.commit(root, new, "reboot", crash_after=position)
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError("Missing interruption")
            assert run(root).returncode == 2
            assert run(root, recover=True).returncode == 0
            assert snapshot(tool, root) == old
            assert run(root, recover=True).returncode == 0
    return 6


def foreign_change(tool):
    """Never erase a third-party update discovered after interruption."""
    with TemporaryDirectory(prefix="usp-receipt-v2-boot-") as directory:
        root = Path(directory)
        _, after = files(tool, root)
        try:
            tool.commit(root, after, "reboot", crash_after=2)
        except KeyboardInterrupt:
            pass
        path = root / ".work-state/CURRENT"
        path.write_bytes(b"FOREIGN_CHECKPOINT")
        assert run(root, recover=True).returncode == 2
        assert path.read_bytes() == b"FOREIGN_CHECKPOINT"
    return 1


def main():
    """Check production refusal plus new-process crash recovery."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = engine()
    production = snapshot(tool, ROOT)
    recovered = interrupted_starts(tool)
    blocked = foreign_change(tool)
    forbidden = run(ROOT, recover=True)
    assert forbidden.returncode == 2
    assert "Production acceptance is not enabled" in forbidden.stderr
    assert run(ROOT).returncode == 0
    assert snapshot(tool, ROOT) == production
    logger.info("V2_STARTUP_RECOVERY_NATIVE=PASS restarts={} rejected={} "
                "production_writes=0", recovered, blocked + 1)


if __name__ == "__main__":
    main()

