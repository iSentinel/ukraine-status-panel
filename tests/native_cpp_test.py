#!/usr/bin/env python3
"""Shared helper: build one desktop C++ test with sanitizers and run it.

Used by the small test scripts next to this file, for example
``tests/neptun-nearby-native.py`` and ``tests/fuel-prices-native.py``.
Each of them only says which source files to compile.
"""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def build_command(sources, include_dirs, binary):
    """Return the g++ command line for the given files.

    Warnings are treated as errors, and the address and undefined
    behaviour checkers are switched on, so memory mistakes fail the test.
    """
    command = [
        shutil.which("g++") or "g++", "-std=c++17", "-Wall", "-Wextra",
        "-Werror", "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
    ]
    for directory in include_dirs:
        command += ["-I", str(directory)]
    command += [str(source) for source in sources]
    return command + ["-o", str(binary)]


def run_native_test(name, sources, include_dirs, arguments=()):
    """Compile ``sources`` into a temporary program and run it.

    name         - short name used in the log and the temporary folder.
    sources      - C++ files to compile (paths).
    include_dirs - folders searched for ``#include`` files.
    arguments    - extra command line arguments for the test program.

    Raises RuntimeError with the program output when the test fails.
    """
    with TemporaryDirectory(prefix=f"usp-{name}-") as directory:
        binary = Path(directory) / name
        subprocess.run(
            build_command(sources, include_dirs, binary), check=True)
        result = subprocess.run(
            [str(binary), *arguments], capture_output=True, text=True,
            check=False)
    text = (result.stdout + result.stderr).strip()
    if result.returncode:
        logger.error("{} failed:\n{}", name, text)
        raise RuntimeError(text)
    logger.info("{}", text)
    return text
