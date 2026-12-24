#!/usr/bin/env python3
"""Validate a future-only page-transition model, never flash a device."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/lcd-page-transition-total-native.cpp"


def compile_and_run(directory):
    """Check a host C++ model with runtime undefined-behavior sanitizing."""
    compiler = shutil.which("g++")
    if not compiler:
        raise RuntimeError("Missing g++ host compiler")
    binary = Path(directory) / "page-transition-model"
    command = [
        compiler, "-std=c++17", "-O1", "-Wall", "-Wextra",
        "-Werror", "-pedantic", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
        str(SOURCE), "-o", str(binary),
    ]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=60)
    result = subprocess.run([str(binary)], check=True,
                            capture_output=True, text=True, timeout=30)
    expected = "LCD_PAGE_TRANSITION_TOTAL_HOST_MODEL=PASS cases=14"
    assert expected in result.stdout
    return result.stdout.strip()


def main():
    """Run a model with no Native API, UART, OTA or firmware compilation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-page-counter-host-") as folder:
        output = compile_and_run(folder)
    logger.info("{} network=False uart=False firmware_build=False "
                "ota=False", output)


if __name__ == "__main__":
    main()
