#!/usr/bin/env python3
"""Test one-producer ISR frame event transport without accessing the panel."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = (Path.cwd() if Path("components/mipi_rgb/mipi_rgb.cpp").is_file()
        else Path(__file__).resolve().parents[1])
FUTURE = ROOT / "tests/future"


def source_contract() -> None:
    """Keep prototype separate from production LCD and physical firmware."""
    producer = ROOT / "components/mipi_rgb/mipi_rgb.cpp"
    source = producer.read_text()
    if "on_frame_buf_complete" not in source:
        raise RuntimeError("Physical frame callback contract changed")
    if "usp_lcd_frame_trace_ring.h" in source:
        raise RuntimeError("Unapproved ISR ring is connected to production")


def compile_run(header: Path, fixture: Path) -> None:
    """Build a bounded producer/consumer concurrency test with sanitizers."""
    with TemporaryDirectory(prefix="usp-isr-ring-") as folder:
        executable = Path(folder) / "frame-ring"
        command = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
            "-pthread", "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all", "-fno-omit-frame-pointer",
            "-fno-pie", "-no-pie",
            "-I", str(header.parent),
            str(fixture), "-o", str(executable),
        ]
        subprocess.run(command, check=True, timeout=80)
        result = subprocess.run(
            [str(executable)], capture_output=True, text=True,
            check=False, timeout=60,
        )
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        expected = "R43308_FRAME_TRACE_RING=PASS ordered60000"
        if expected not in result.stdout:
            raise RuntimeError("Required concurrency proof missing")
        logger.info("{}", result.stdout.strip())


def main() -> None:
    """Use future-only sources; provide help and safe overrides for QA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path,
                        default=FUTURE / "usp_lcd_frame_trace_ring.h")
    parser.add_argument("--fixture", type=Path,
                        default=ROOT / "tests/lcd-frame-isr-trace-native.cpp")
    args = parser.parse_args()
    source_contract()
    compile_run(args.header, args.fixture)


if __name__ == "__main__":
    main()
