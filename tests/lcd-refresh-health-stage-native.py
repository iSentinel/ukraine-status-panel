#!/usr/bin/env python3
"""Compile future-only LCD refresh health counters with UBSan and Xtensa."""

import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "prototypes/lcd-next"
LVGL = ROOT / "components/lvgl"
CPP = ROOT / "tests/lcd-refresh-health-stage-native.cpp"
COMPILE_DB = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
              "build/compile_commands.json")


def compile_host(output):
    """Run actual C++ logic under UBSan in an isolated temporary folder."""
    compiler = shutil.which("g++")
    if not compiler:
        raise RuntimeError("g++ unavailable")
    command = [compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=undefined", "-fno-sanitize-recover=all",
               "-I", str(STAGE), "-I", str(LVGL), str(CPP),
               "-o", str(output)]
    subprocess.run(command, check=True, timeout=90)
    subprocess.run([str(output)], check=True, timeout=30)


def target_compile(output):
    """Reuse pinned production Xtensa build flags without touching firmware."""
    rows = json.loads(COMPILE_DB.read_text())
    targets = [x for x in rows if x["file"].endswith(
        "/src/esphome/components/usp_shelly_em/shelly_em_client.cpp")]
    if len(targets) != 1:
        raise RuntimeError("Unexpected ESP32-S3 toolchain compile entries")
    row = targets[0]
    command = shlex.split(row["command"])
    if "xtensa-esp32s3-elf-g++" not in Path(command[0]).name:
        raise RuntimeError("Wrong target compiler")
    idx = command.index("-c")
    command[idx:idx + 2] = ["-c", str(CPP)]
    idx = command.index("-o")
    command[idx:idx + 2] = ["-o", str(output)]
    command.extend(["-I", str(STAGE), "-I", str(LVGL), "-Werror"])
    subprocess.run(command, cwd=row["directory"], check=True, timeout=120)
    if output.read_bytes()[:4] != b"\x7fELF":
        raise RuntimeError("Target compiler did not produce an ELF object")


def main():
    """Run host and optional real Xtensa object compile, no flashing."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xtensa", action="store_true",
                        help="Also compile isolated ESP32-S3 object")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="usp-lcd-health-") as folder:
        directory = Path(folder)
        compile_host(directory / "native-test")
        if args.xtensa:
            target_compile(directory / "stage.o")
    logger.info("LCD_REFRESH_HEALTH_NATIVE=PASS ubsan=1 xtensa={} "
                "physical_device=0", int(args.xtensa))


if __name__ == "__main__":
    main()
