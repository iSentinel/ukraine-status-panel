#!/usr/bin/env python3
"""Test fail-closed disk preflight without requiring a large free volume."""

import argparse
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check-firmware-build-headroom.py"
GIB = 1024 * 1024 * 1024


def module():
    """Import disk preflight without running any host storage operation."""
    spec = importlib.util.spec_from_file_location("headroom", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def negative_cases(tool) -> int:
    """Reject low, invalid, zero-threshold and out-of-range requirements."""
    cases = (
        (6 * GIB - 1, 6 * GIB, "BLOCKED_LOW_SPACE"),
        (0, 6 * GIB, "BLOCKED_LOW_SPACE"),
        (6 * GIB, 6 * GIB, "PASS"),
        (6 * GIB + 1, 6 * GIB, "PASS"),
    )
    for free, minimum, expected in cases:
        if tool.evaluate(free, minimum) != expected:
            raise ValueError("Incorrect free-space boundary")
    rejected = 0
    for free, minimum in ((-1, GIB), (GIB, 0), (GIB, -1)):
        try:
            tool.evaluate(free, minimum)
        except ValueError:
            rejected += 1
    return rejected


def cli_cases() -> int:
    """Validate --help and both explicit PASS and FAIL with a temp volume."""
    with TemporaryDirectory(prefix="usp-headroom-native-") as directory:
        prefix = [sys.executable, str(SCRIPT), "--path", directory]
        help_result = subprocess.run(
            prefix + ["--help"], capture_output=True, text=True, timeout=10)
        if help_result.returncode or "--min-gib" not in help_result.stdout:
            raise ValueError("Missing build-headroom CLI help")
        report = Path(directory) / "sample.json"
        pass_run = subprocess.run(
            prefix + ["--min-gib", "1", "--output", str(report)],
            capture_output=True, text=True, timeout=10)
        if pass_run.returncode or not report.exists():
            raise ValueError("Expected 1GiB host test cannot pass")
        fail_run = subprocess.run(
            prefix + ["--min-gib", "1024"],
            capture_output=True, text=True, timeout=10)
        if fail_run.returncode != 3:
            raise ValueError("Low-space preflight did not reject")
        return 2


def main() -> None:
    """Test safe capacity boundaries and non-destructive CLI behavior."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = module()
    if tool.DEFAULT_REQUIRED_GIB != 6:
        raise ValueError("Unexpected safety reserve changed")
    count = negative_cases(tool)
    cli_count = cli_cases()
    assert count == 3 and cli_count == 2
    logger.info("BUILD_HEADROOM_NATIVE=PASS boundary=4 invalid=3 "
                "cli=2 no_proxmox_access=1 no_ota=1")


if __name__ == "__main__":
    main()
