#!/usr/bin/env python3
"""Exercise endpoint changes during real Shelly client HTTP handling."""

import argparse
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]


def main():
    """Compile the actual component with deterministic HTTP callbacks."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    spec = importlib.util.spec_from_file_location(
        "weather_dependencies", ROOT / "tests/weather-integrity-native.py"
    )
    dependency = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dependency)
    with TemporaryDirectory(prefix="usp-shelly-config-") as folder:
        binary = Path(folder) / "test"
        command = [
            "g++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pthread",
            "-fsanitize=undefined",
            "-fno-sanitize-recover=all",
            "-I",
            str(ROOT / "tests/shelly_host/stubs"),
            "-I",
            str(ROOT / "tests/weather_host/stubs"),
            "-I",
            str(ROOT / "components/usp_shelly_em"),
            "-isystem",
            str(dependency.dependency_path()),
            str(ROOT / "components/usp_shelly_em/shelly_em_client.cpp"),
            str(ROOT / "tests/shelly_host/config-generation.cpp"),
            "-o",
            str(binary),
        ]
        subprocess.run(command, check=True, timeout=60)
        subprocess.run([str(binary)], check=True, timeout=15)
    logger.info("SHELLY_CONFIG_NATIVE=PASS device_access=0")


if __name__ == "__main__":
    main()
