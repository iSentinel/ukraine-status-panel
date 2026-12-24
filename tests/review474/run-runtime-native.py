#!/usr/bin/env python3
"""Compile actual candidate runtime with isolated platform mocks."""

import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "migrations/review474-memory/components/lvgl"
MOCKS = runpy.run_path(str(ROOT / "tests/review472/run-runtime-native.py"))["MOCKS"]


def run():
    """Keep actual candidate headers byte-identical; mock only platform APIs."""
    with TemporaryDirectory(prefix="usp474-runtime-") as temp:
        folder = Path(temp)
        paths = list(SOURCE.glob("memory-*.h")) + list(SOURCE.glob("terminal-*.h"))
        paths.extend([SOURCE / "usp_lcd_task_snapshot.h", SOURCE / "rgb-admission.h"])
        for path in paths:
            shutil.copy2(path, folder / path.name)
        for name, body in MOCKS.items():
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body)
        binary = folder / "native"
        subprocess.run(["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-no-pie", "-I", str(folder),
                        str(Path(__file__).with_name("runtime-native.cpp")),
                        "-o", str(binary)], check=True, timeout=45)
        subprocess.run([str(binary)], check=True, timeout=10)
    logger.info("RUNTIME474_HOST_SANITIZERS=PASS")


def main():
    """Run model QA without hardware contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()


if __name__ == "__main__":
    main()
