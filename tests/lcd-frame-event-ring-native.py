#!/usr/bin/env python3
"""Compile isolated LCD event ring C++ tests under ASan and UBSan."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "tests/future"
SOURCE = ROOT / "tests/lcd-frame-event-ring-native.cpp"


def compile_and_run(folder):
    """Build host-only prototype with sanitizers, not firmware."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ unavailable")
    output = Path(folder) / "lcd-ring-test"
    command = [
        compiler, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
        "-I", str(HEADER), str(SOURCE), "-o", str(output),
    ]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=75)
    result = subprocess.run([str(output)], check=True,
                            capture_output=True, text=True, timeout=30)
    if "LCD_FRAME_RING=PASS cases=6" not in result.stdout:
        raise ValueError("Missing expected bounded ring tests")
    return result.stdout.strip()


def main():
    """Validate no-heap future model with no network or ESP32 access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-future-frame-ring-") as temp:
        message = compile_and_run(temp)
    logger.info("{} asan=True ubsan=True firmware_builds=0", message)


if __name__ == "__main__":
    main()
