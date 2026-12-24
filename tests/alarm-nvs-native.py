#!/usr/bin/env python3
"""Run direct NVS alarm durability cases without ESP32, Wi-Fi, or audio."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def verify(binary: Path) -> None:
    """Compile direct NVS mock and check exact source behavior under sanitizers."""
    command = [
        shutil.which("g++") or "g++",
        "-std=c++17", "-Wall", "-Wextra", "-Werror",
        "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
        "-I", str(ROOT / "tests/alarm_host/shims"),
        "-I", str(ROOT / "components/usp_alarm"),
        "-I", str(ROOT / "include"),
        str(ROOT / "tests/alarm-nvs-native.cpp"),
        "-o", str(binary),
    ]
    subprocess.run(command, check=True)
    result = subprocess.run([str(binary)], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    logger.info("{}", result.stdout.strip())


def main() -> None:
    """Execute bounded local tests, never accessing device credentials."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-alarm-nvs-") as directory:
        verify(Path(directory) / "alarm-nvs")


if __name__ == "__main__":
    main()
