#!/usr/bin/env python3
"""Syntax-check staged Shelly transport with pinned ESP32-S3 compiler."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "firmware/.esphome/build/ukraine-status-panel/build"
DB = BUILD / "compile_commands.json"
STAGE = ROOT / "prototypes/shelly-multimodel"
SOURCE = ROOT / "tests/shelly-xtensa-compile-stage.cpp"


def original_compile():
    """Find the actual Shelly component's pinned build command."""
    rows = json.loads(DB.read_text())
    targets = [row for row in rows if row["file"].endswith(
        "/src/esphome/components/usp_shelly_em/shelly_em_client.cpp")]
    if len(targets) != 1:
        raise RuntimeError("Expected one production Shelly compile entry")
    item = targets[0]
    command = shlex.split(item["command"])
    if "xtensa-esp32s3-elf-g++" not in Path(command[0]).name:
        raise RuntimeError("Build database does not target ESP32-S3")
    return item["directory"], command


def syntax_command(command):
    """Reuse flags without producing or overwriting any build output."""
    command = list(command)
    index = command.index("-c")
    command[index:index + 2] = ["-fsyntax-only", str(SOURCE)]
    if "-o" in command:
        index = command.index("-o")
        del command[index:index + 2]
    command.extend(["-I" + str(STAGE),
                    "-I" + str(ROOT / "firmware/include"), "-Werror"])
    return command


def object_command(command, output):
    """Compile the translation unit to a temporary Xtensa object."""
    command = list(command)
    index = command.index("-fsyntax-only")
    command[index] = "-c"
    command.extend(["-o", str(output)])
    return command


def main():
    """Run actual Xtensa C++ frontend, not a firmware build/flash."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit-object", action="store_true",
                        help="Compile an ephemeral Xtensa ELF object")
    args = parser.parse_args()
    if not DB.exists() or not SOURCE.exists():
        raise RuntimeError("Pinned compile DB or stage source missing")
    directory, original = original_compile()
    command = syntax_command(original)
    if not args.emit_object:
        subprocess.run(command, cwd=directory, check=True, timeout=120)
        logger.info("SHELLY_XTENSA_SYNTAX=PASS pinned ESP32-S3 C++ frontend")
        return
    with TemporaryDirectory(prefix="usp-shelly-xtensa-") as temp:
        output = Path(temp) / "candidate-shelly.o"
        object_args = object_command(command, output)
        subprocess.run(object_args, cwd=directory, check=True, timeout=120)
        assert output.read_bytes().startswith(b"\x7fELF")
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        logger.info("SHELLY_XTENSA_OBJECT=PASS bytes={} sha256={}",
                    output.stat().st_size, digest)


if __name__ == "__main__":
    main()
