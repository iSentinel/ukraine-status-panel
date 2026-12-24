#!/usr/bin/env python3
"""Run bounded future-only FreeRTOS mailbox host concurrency regressions."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("lcd-freertos-mailbox-host-native.cpp", "FREERTOS_MAILBOX_HOST=PASS"),
    ("lcd-freertos-mailbox-multi-reader-native.cpp",
     "FREERTOS_MAILBOX_MULTIREADER_HOST=PASS"),
    ("lcd-freertos-mailbox-lifecycle-native.cpp",
     "FREERTOS_MAILBOX_LIFECYCLE_HOST=PASS cases=12"),
)


def test_one(source, marker, folder):
    """Compile with a host-only FreeRTOS shim and check exact output."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ is required for native concurrency QA")
    binary = folder / "mailbox"
    args = [compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
            "-Werror", "-pedantic", "-fsanitize=undefined",
            "-fno-sanitize-recover=all", "-pthread", "-I",
            str(ROOT / "tests/fixtures/lcd-freertos"), "-I",
            str(ROOT / "include"), str(ROOT / "tests" / source),
            "-o", str(binary)]
    subprocess.run(args, check=True, capture_output=True,
                   text=True, timeout=90)
    result = subprocess.run([str(binary)], check=True,
                            capture_output=True, text=True, timeout=45)
    if marker not in result.stdout:
        raise AssertionError(f"Mailbox acceptance marker absent: {source}")


def main():
    """Check 1 writer, 2 readers, and reboot/baseline fail-closed behavior."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-mailbox-native-") as temporary:
        for source, marker in CASES:
            test_one(source, marker, Path(temporary))
    logger.info("LCD_FREERTOS_MAILBOX_NATIVE=PASS cases={} host_only=True",
                len(CASES))


if __name__ == "__main__":
    main()
