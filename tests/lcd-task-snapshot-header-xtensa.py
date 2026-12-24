#!/usr/bin/env python3
"""Check future LCD snapshot header with real pinned ESP32-S3 compiler."""

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "include/usp_lcd_task_snapshot.h"


def pinned_command():
    """Reuse validated compile_commands entry from ESP32-S3 QA profile."""
    path = ROOT / "tests/mains-color-xtensa-syntax.py"
    spec = spec_from_file_location("pinned_xtensa", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compile_command()


def check_syntax():
    """Compile target syntax with strict warnings and preserve source SHA."""
    original = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    directory, base = pinned_command()
    with TemporaryDirectory(prefix="usp-lcd-task-xtensa-") as temporary:
        source = Path(temporary) / "task-snapshot.cpp"
        source.write_text(
            f'#include "{HEADER}"\n'
            'void check_lcd_task_snapshot() {\n'
            '  usp::LcdTaskSnapshot value;\n'
            '  char buffer[48]{};\n'
            '  value.accept_page(0);\n'
            '  value.accept_page(1);\n'
            '  (void)value.format(buffer, sizeof(buffer));\n'
            '}\n')
        args = list(base)
        args[args.index("-c") + 1] = str(source)
        args.remove("-c")
        output = args.index("-o")
        del args[output:output + 2]
        args.extend(["-fsyntax-only", "-Werror"])
        result = subprocess.run(args, cwd=directory, capture_output=True,
                                text=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr[-2500:])
    if hashlib.sha256(HEADER.read_bytes()).hexdigest() != original:
        raise RuntimeError("Header changed during target check")


def main():
    """Validate target syntax only, without firmware image generation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_syntax()
    logger.info("LCD_TASK_SNAPSHOT_XTENSA_SYNTAX=PASS target=esp32s3")


if __name__ == "__main__":
    main()
