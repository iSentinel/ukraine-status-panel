#!/usr/bin/env python3
"""Compile only the prototype adapter with the frozen .471 target flags."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / ("artifacts/ai-quota466-20261123/hidden471-chat-072134/"
             "frozen-471/compile_commands.json")
HEADER = Path(__file__).with_name("memory-window-espidf.h")


def target():
    """Select the original ESP32-S3 main translation-unit options."""
    rows = json.loads(DB.read_text())
    matches = [row for row in rows if row["file"].endswith("/src/main.cpp")]
    if len(matches) != 1:
        raise ValueError("Ambiguous target command")
    row = matches[0]
    args = shlex.split(row["command"])
    if Path(args[0]).name != "xtensa-esp32s3-elf-g++":
        raise ValueError("Unexpected target compiler")
    return row["directory"], args


def compile_probe():
    """Compile an isolated object without modifying any build directory."""
    original = sha256(DB.read_bytes()).hexdigest()
    directory, args = target()
    with TemporaryDirectory(prefix="usp-memory-target-") as folder:
        source = Path(folder) / "probe.cpp"
        output = Path(folder) / "probe.o"
        source.write_text(
            f'#include "{HEADER}"\n'
            'using namespace usp_memory_window;\n'
            'Snapshot probe(Context (*read)()) {\n'
            '  EspIdfProvider provider{read};\n'
            '  return capture(provider);\n'
            '}\n'
        )
        args[args.index("-c") + 1] = str(source)
        args[args.index("-o") + 1] = str(output)
        args.extend(["-Werror", "-fstack-usage"])
        subprocess.run(args, cwd=directory, check=True, timeout=90)
        assert output.read_bytes()[:4] == b"\x7fELF"
        logger.info("TARGET_OBJECT_BYTES={}", output.stat().st_size)
        for report in Path(folder).glob("*.su"):
            for line in report.read_text().splitlines():
                if "probe(" in line:
                    logger.info("STACK_USAGE {}", line)
    assert sha256(DB.read_bytes()).hexdigest() == original


def main():
    """Expose help and perform one target-only object check."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compile_probe()
    logger.info("MEMORY_WINDOW_XTENSA=PASS object_only no_link_no_flash")


if __name__ == "__main__":
    main()
