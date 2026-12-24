#!/usr/bin/env python3
"""Test future-only LVGL task owner guard with native concurrency models."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("lcd-task-owner-guard-native.cpp",
     "LVGL_TASK_OWNER_GUARD_HOST=PASS"),
    ("lcd-task-owner-guard-stress-native.cpp",
     "TASK_OWNER_GUARD_CONCURRENCY=PASS"),
)


def run_case(source, marker, folder):
    """Compile host FreeRTOS task shim and demand guarded acceptance."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ is required for this host-only QA")
    binary = folder / "guard"
    args = [compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
            "-Werror", "-pedantic", "-fsanitize=undefined",
            "-fno-sanitize-recover=all", "-pthread",
            "-I", str(ROOT / "tests/fixtures/lcd-task-owner"),
            "-I", str(ROOT / "tests/fixtures/lcd-freertos"),
            "-I", str(ROOT / "include"),
            str(ROOT / "tests" / source), "-o", str(binary)]
    subprocess.run(args, check=True, capture_output=True,
                   text=True, timeout=90)
    result = subprocess.run([str(binary)], check=True,
                            capture_output=True, text=True, timeout=45)
    if marker not in result.stdout:
        raise AssertionError(f"Missing owner guard marker: {source}")


def main():
    """Validate same-task producer and off-task reader / rejected writer."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-task-owner-") as folder:
        for source, marker in CASES:
            run_case(source, marker, Path(folder))
    logger.info("LCD_TASK_OWNER_GUARD_NATIVE=PASS cases={} host_only=True",
                len(CASES))


if __name__ == "__main__":
    main()
