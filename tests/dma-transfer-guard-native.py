#!/usr/bin/env python3
"""Test proposed DMA lifetime ownership without touching physical hardware."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path.cwd() if Path("components/lvgl").is_dir() else Path(__file__).resolve().parents[1]


def verify_sources() -> None:
    """Require the existing driver to retain DMA lifetime protection."""
    source = (ROOT / "components/lvgl/lvgl_esphome.cpp").read_text()
    required = (
        "xSemaphoreTake(native_copy_dma.done, portMAX_DELAY);",
        "xSemaphoreTake(done, portMAX_DELAY);",
        "qa_frame_dma_done",
    )
    if any(text not in source for text in required):
        raise RuntimeError("Production DMA lifetime guard changed unexpectedly")


def run(header: Path, fixture: Path) -> None:
    """Compile and run an isolated host contract with sanitizers enabled."""
    with TemporaryDirectory(prefix="usp-dma-owner-") as folder:
        binary = Path(folder) / "guard"
        cmd = [
            shutil.which("g++") or "g++",
            "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            "-I", str(header.parent), str(fixture), "-o", str(binary),
        ]
        subprocess.run(cmd, check=True)
        result = subprocess.run([str(binary)], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        logger.info("{}", result.stdout.strip())


def main() -> None:
    """Keep current production code read-only; no OTA or driver reset."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path)
    parser.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    verify_sources()
    stage = ROOT / "tests"
    run(args.header or ROOT / "tests/future/usp_dma_transfer_guard.h",
        args.fixture or ROOT / "tests/dma-transfer-guard-native.cpp")


if __name__ == "__main__":
    main()
