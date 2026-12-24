#!/usr/bin/env python3
"""Syntax-check the Telegram-aligned mains header with actual ESP32-S3 flags."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
DATABASE = (ROOT / "firmware/.esphome/build/usp-panel-lcd-health-qa/"
            "build/compile_commands.json")
HEADERS = (
    ROOT / "firmware/include/usp_mains_header.h",
    ROOT / "prototypes/shelly-multimodel/esp_component/"
    "usp_shelly_next/usp_mains_header.h",
)


def compile_command():
    """Find the real pinned ESP-IDF Xtensa compiler options."""
    entries = json.loads(DATABASE.read_text())
    found = [row for row in entries if row["file"].endswith(
        "/src/esphome/components/usp_shelly_next/shelly_next_client.cpp")]
    if len(found) != 1:
        raise ValueError("Expected exactly one Shelly Next target")
    args = shlex.split(found[0]["command"])
    if "xtensa-esp32s3-elf-g++" not in Path(args[0]).name:
        raise ValueError("Unexpected target compiler")
    return found[0]["directory"], args


def check_header(path, directory, base, temp):
    """Compile only target syntax and verify no original bytes changed."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source = temp / "mains-syntax.cpp"
    source.write_text(
        f'#include "{path}"\n'
        "void check() {\n"
        "  auto level = usp_mains_header::classify_voltage(190.0f);\n"
        "  auto state = usp_mains_header::present(\n"
        "      true, true, 1U, false, true, true, false, 190.0f);\n"
        "  (void)level;\n"
        "  (void)state;\n"
        "}\n"
    )
    args = list(base)
    args[args.index("-c") + 1] = str(source)
    args.remove("-c")
    output = args.index("-o")
    del args[output:output + 2]
    args.extend(["-fsyntax-only", "-Werror"])
    result = subprocess.run(args, cwd=directory, text=True,
                            capture_output=True, timeout=110)
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:])
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Source header changed during syntax check")


def main():
    """Test both identical source headers without generating firmware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    if HEADERS[0].read_bytes() != HEADERS[1].read_bytes():
        raise RuntimeError("Source and staged Shelly headers differ")
    directory, base = compile_command()
    with TemporaryDirectory(prefix="usp-mains-xtensa-") as folder:
        for header in HEADERS:
            check_header(header, directory, base, Path(folder))
    logger.info("MAINS_COLOR_XTENSA_SYNTAX=PASS headers=2 no_binary")


if __name__ == "__main__":
    main()
