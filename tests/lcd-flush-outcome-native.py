#!/usr/bin/env python3
"""Run future-only RGB flush lifecycle host checks with sanitizers."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FUTURE = ROOT / "tests/future"
SOURCE = ROOT / "tests/lcd-flush-outcome-native.cpp"


def compile_run(folder):
    """Compile only an isolated host test, never the firmware image."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("Missing g++")
    executable = Path(folder) / "lcd-flush-outcome"
    subprocess.run(
        [compiler, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
         "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
         "-I", str(FUTURE), str(SOURCE), "-o", str(executable)],
        check=True, capture_output=True, text=True, timeout=60)
    result = subprocess.run(
        [str(executable)], check=True, capture_output=True,
        text=True, timeout=25)
    assert "LCD_FLUSH_OUTCOME=PASS cases=8" in result.stdout
    return result.stdout.strip()


def main():
    """Run 8 simulated transitions without hardware or network I/O."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-future-flush-") as temporary:
        result = compile_run(temporary)
    logger.info("{} asan=True ubsan=True firmware_builds=0", result)


if __name__ == "__main__":
    main()
