#!/usr/bin/env python3
"""Validate static FreeRTOS ISR queue with host-only simulated task traffic."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = (Path.cwd() if Path("components/mipi_rgb/mipi_rgb.cpp").is_file()
        else Path(__file__).resolve().parents[1])
HEADER = ROOT / "tests/future/usp_lcd_frame_static_queue.h"
FIXTURE = ROOT / "tests/lcd-frame-freertos-queue-native.cpp"
STUBS = ROOT / "tests/fixtures/lcd_frame_static_queue/stubs"


def verify_production_untouched() -> None:
    """Fail if the proposed queue was added to the physical LCD driver."""
    driver = (ROOT / "components/mipi_rgb/mipi_rgb.cpp").read_text()
    if "usp_lcd_frame_static_queue.h" in driver:
        raise RuntimeError("Future queue unexpectedly wired into production")


def compile_and_run(header: Path, fixture: Path) -> None:
    """Compile and run concurrency, overflow and static allocation checks."""
    with TemporaryDirectory(prefix="usp-freertos-frame-") as folder:
        binary = Path(folder) / "queue"
        args = [
            shutil.which("g++") or "g++", "-std=c++17",
            "-O1", "-Wall", "-Wextra", "-Werror", "-pthread",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-fno-omit-frame-pointer", "-fno-pie", "-no-pie",
            "-I", str(header.parent), "-I", str(STUBS),
            str(fixture), "-o", str(binary),
        ]
        subprocess.run(args, check=True, timeout=80)
        result = subprocess.run(
            [str(binary)], capture_output=True, text=True,
            check=False, timeout=80,
        )
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        if "R43308_FREERTOS_STATIC_QUEUE_HOST=PASS" not in result.stdout:
            raise RuntimeError("Required simulation PASS marker missing")
        logger.info("{}", result.stdout.strip())


def main() -> None:
    """Host-only contract test; no firmware compilation or device writes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path, default=HEADER)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    args = parser.parse_args()
    verify_production_untouched()
    compile_and_run(args.header, args.fixture)


if __name__ == "__main__":
    main()
