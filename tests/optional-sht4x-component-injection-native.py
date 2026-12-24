#!/usr/bin/env python3
"""Compile the real optional SHT4x driver with simulated I2C failures."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
STUBS = ROOT / "tests/fixtures/sht4x_host/stubs"
COMPONENT = ROOT / "components/usp_optional_sht4x"


def native(source: Path, fixture: Path) -> None:
    """Exercise the actual driver under ASan and UBSan."""
    with TemporaryDirectory(prefix="usp-sht4x-fault-") as folder:
        executable = Path(folder) / "sht4x-real"
        cmd = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-fno-pie", "-no-pie", "-I", str(STUBS), "-I",
            str(COMPONENT), str(fixture), str(source), "-o",
            str(executable),
        ]
        subprocess.run(cmd, check=True, timeout=100)
        result = subprocess.run(
            [str(executable)], capture_output=True, text=True,
            check=False, timeout=35,
        )
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        logger.info("{}", result.stdout.strip())


def main() -> None:
    """Run a bounded host test with selectable mutation input."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=COMPONENT /
                        "optional_sht4x.cpp")
    parser.add_argument("--fixture", type=Path, default=ROOT /
                        "tests/optional-sht4x-component-injection-native.cpp")
    args = parser.parse_args()
    native(args.source, args.fixture)


if __name__ == "__main__":
    main()
