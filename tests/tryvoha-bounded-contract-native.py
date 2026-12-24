#!/usr/bin/env python3
"""Compile future-only Tryvoha snapshot contract with native sanitizers."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def compile_and_run(compiler):
    """Build only a small native fixture, never an ESP32 firmware image."""
    with TemporaryDirectory(prefix="usp-tryvoha-contract-") as folder:
        output = Path(folder) / "contract"
        command = [
            compiler, "-std=c++17", "-O0", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(ROOT / "include"), "-I", str(ROOT / "tests/future"),
            str(ROOT / "tests/tryvoha-bounded-contract-native.cpp"),
            "-o", str(output),
        ]
        subprocess.run(command, check=True, timeout=30,
                       capture_output=True, text=True)
        return subprocess.run([str(output)], check=True, timeout=20,
                              capture_output=True, text=True).stdout


def main():
    """Check future contract with bounded runtime and no external data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="g++")
    args = parser.parse_args()
    compiler = shutil.which(args.compiler)
    if not compiler:
        parser.error("C++ compiler not found")
    result = compile_and_run(compiler)
    assert "TRYVOHA_BOUNDED_CONTRACT=PASS cases=18" in result
    logger.info("{}", result.strip())


if __name__ == "__main__":
    main()
