#!/usr/bin/env python3
"""Exhaustively test future-only DMA lease safety without panel access."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "tests/future/usp_dma_transfer_guard.h"
FIXTURE = ROOT / "tests/r43308-dma-state-sweep450-native.cpp"
PRODUCTION = ROOT / "components/lvgl/lvgl_esphome.cpp"


def compile_run(include: Path, binary: Path) -> subprocess.CompletedProcess:
    """Build exact guard with sanitizers and execute event interleavings."""
    command = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror",
        "-fsanitize=undefined", "-fno-sanitize-recover=all",
        "-I", str(include), str(FIXTURE), "-o", str(binary),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=60)
    return subprocess.run(
        [str(binary)], capture_output=True, text=True, timeout=50,
    )


def mutant_test(directory: Path, source: str) -> None:
    """Reject quarantined transfers becoming available for buffer reuse."""
    old = "bool can_reuse() const { return phase_ == Phase::IDLE; }"
    new = (
        "bool can_reuse() const { return phase_ == Phase::IDLE || "
        "phase_ == Phase::QUARANTINED; }"
    )
    if source.count(old) != 1:
        raise ValueError("TransferGuard mutation anchor changed")
    directory.mkdir()
    (directory / HEADER.name).write_text(source.replace(old, new))
    result = compile_run(directory, directory / "mutant")
    if result.returncode == 0 or "Assertion" not in result.stderr:
        raise ValueError("Unsafe DMA buffer reuse mutation not detected")


def main() -> None:
    """Scan serialized callback histories, never edit the real DMA path."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    before = sha256(PRODUCTION.read_bytes()).hexdigest()
    model = HEADER.read_text()
    with TemporaryDirectory(prefix="usp-r43308-dma-sweep-") as temporary:
        folder = Path(temporary)
        good = compile_run(HEADER.parent, folder / "good")
        if good.returncode or "R43308_DMA_SWEEP450=PASS" not in good.stdout:
            raise ValueError("DMA ownership exploration failed")
        logger.info("{}", good.stdout.strip())
        mutant_test(folder / "mutant", model)
    if before != sha256(PRODUCTION.read_bytes()).hexdigest():
        raise ValueError("Frozen production driver changed")
    logger.info("R43308_DMA_SWEEP450_NATIVE=PASS "
                "negative_mutation=DETECTED device_calls=0 ota=0")


if __name__ == "__main__":
    main()
