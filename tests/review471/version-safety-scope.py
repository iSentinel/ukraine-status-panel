#!/usr/bin/env python3
"""Verify current-version pin rejection and frozen-history tolerance."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("static-test-version-safety.py", "firmware_version_guard.py")


def setup(root):
    """Create an isolated copy without links to production firmware."""
    tests = root / "tests"
    tests.mkdir()
    for name in SOURCES:
        shutil.copy2(ROOT / "tests" / name, tests / name)
    firmware = root / "firmware"
    firmware.mkdir()
    return tests, firmware / "ukraine-status-panel.yaml"


def run(path):
    """Execute only the copied guard and capture its result."""
    return subprocess.run(
        ["python3", str(path)], cwd=path.parent,
        capture_output=True, text=True, timeout=10
    )


def check():
    """Reject the current pin, preserve historic markers and future pin."""
    with TemporaryDirectory(prefix="usp-version-scope-") as temp:
        tests, config = setup(Path(temp))
        checker = tests / "static-test-version-safety.py"
        sample = tests / "synthetic-current-pin.py"
        config.write_text('substitutions:\n  firmware_version: "0.115.415-dev"\n')
        sample.write_text('x = \'  firmware_version: "0.115.451-dev"\'\n')
        result = run(checker)
        assert result.returncode == 0, result.stderr
        sample.write_text('x = \'  firmware_version: "0.115.415-dev"\'\n')
        result = run(checker)
        assert result.returncode != 0
        assert "synthetic-current-pin.py" in result.stderr
        config.write_text('substitutions:\n  firmware_version: "0.115.451-dev"\n')
        result = run(checker)
        assert result.returncode == 0, result.stderr
        sample.write_text('x = \'  firmware_version: "0.115.451-dev"\'\n')
        result = run(checker)
        assert result.returncode != 0
        assert "synthetic-current-pin.py" in result.stderr
    logger.info("VERSION_SCOPE=PASS current_pin_rejected archived_allowed future_pin_rejected")


def main():
    """Exercise the guard on temporary data only."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()


if __name__ == "__main__":
    main()
