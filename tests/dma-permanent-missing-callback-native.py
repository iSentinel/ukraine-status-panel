#!/usr/bin/env python3
"""Test a future-only DMA quarantine when the ISR callback never arrives."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "tests/future/usp_dma_transfer_guard.h"
FIXTURE = ROOT / "tests/dma-permanent-missing-callback-native.cpp"
PRODUCTION = ROOT / "components/lvgl/lvgl_esphome.cpp"


def compile_run(include: Path, directory: Path) -> bool:
    """Build the exact test with UBSan and report assertion outcomes."""
    target = directory / "dma-contract"
    cmd = [
        shutil.which("g++") or "g++",
        "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
        "-fsanitize=undefined", "-fno-sanitize-recover=all",
        "-I", str(include), str(FIXTURE), "-o", str(target),
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=90)
    run = subprocess.run([str(target)], capture_output=True,
                         text=True, timeout=35)
    return run.returncode == 0 and (
        "R43308_DMA_NO_CALLBACK_NATIVE=PASS" in run.stdout)


def test_mutation(work: Path) -> None:
    """Show that allowing reuse while quarantined breaks the contract."""
    original = HEADER.read_text()
    old = "bool can_reuse() const { return phase_ == Phase::IDLE; }"
    new = ("bool can_reuse() const { "
           "return phase_ == Phase::IDLE || "
           "phase_ == Phase::QUARANTINED; }")
    if original.count(old) != 1:
        raise ValueError("TransferGuard API drift")
    mutated = work / "mutant"
    mutated.mkdir()
    (mutated / HEADER.name).write_text(original.replace(old, new))
    assert not compile_run(mutated, mutated)


def main() -> None:
    """Run isolation tests without changing real LCD/DMA code."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    before = sha256(PRODUCTION.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="usp-dma-missing-callback-") as folder:
        work = Path(folder)
        assert compile_run(HEADER.parent, work)
        test_mutation(work)
    assert sha256(PRODUCTION.read_bytes()).hexdigest() == before
    logger.info("R43308_DMA_NO_CALLBACK_NATIVE=PASS "
                "cases=4 quarantine_attempts=10000 "
                "mutation_rejected=1 production_unchanged=1")


if __name__ == "__main__":
    main()
