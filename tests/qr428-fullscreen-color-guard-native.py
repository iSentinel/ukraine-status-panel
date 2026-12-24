#!/usr/bin/env python3
"""Compile and execute isolated QR428 color equality C++ host assertions."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/qr428-fullscreen-color-guard-native.cpp"
INCLUDE = ROOT / "firmware/include"
EXPECTED = "QR428_FULLSCREEN_COLOR_GUARD_NATIVE=PASS"


def compile_test(compiler, executable):
    """Compile only a host C++ test, not the ESP32 firmware."""
    command = [compiler, "-std=c++17", "-O2", "-Wall", "-Wextra",
               "-Werror", "-I", str(INCLUDE), str(SOURCE),
               "-o", str(executable)]
    result = subprocess.run(command, capture_output=True,
                            text=True, check=False, timeout=90)
    assert result.returncode == 0, result.stderr[-1000:]


def execute_test(executable):
    """Require the complete C++ scenario to return success."""
    result = subprocess.run([str(executable)], capture_output=True,
                            text=True, check=False, timeout=60)
    assert result.returncode == 0, result.stderr[-1000:]
    assert EXPECTED in result.stdout


def main():
    """Provide a reproducible CLI wrapper for host-only regression."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    assert compiler and SOURCE.is_file()
    with TemporaryDirectory(prefix="qr428-cache-host-") as name:
        program = Path(name) / "color_guard"
        compile_test(compiler, program)
        execute_test(program)
    logger.info("{} cpp17=YES full27=YES no_device=true", EXPECTED)


if __name__ == "__main__":
    main()
