#!/usr/bin/env python3
"""Run future-only SPSC frame transfer with host ASan/UBSan."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/lcd-frame-spsc-handoff-native.cpp"
HEADERS = ROOT / "tests/future"


def compile_run(directory):
    """Compile host-only C++, never a firmware image."""
    compiler = shutil.which("g++")
    if not compiler:
        raise RuntimeError("Missing g++")
    binary = Path(directory) / "lcd-spsc"
    command = [
        compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
        "-Werror", "-pthread", "-fsanitize=address,undefined",
        "-fno-sanitize-recover=all", "-I", str(HEADERS),
        str(SOURCE), "-o", str(binary),
    ]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=80)
    result = subprocess.run([str(binary)], check=True,
                            capture_output=True, text=True, timeout=35)
    assert "LCD_FRAME_SPSC=PASS cases=5" in result.stdout
    return result.stdout.strip()


def main():
    """Run pure host model without contacting an ESP32."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-lcd-spsc-host-") as folder:
        result = compile_run(folder)
    logger.info("{} asan=True ubsan=True device_writes=0", result)


if __name__ == "__main__":
    main()
