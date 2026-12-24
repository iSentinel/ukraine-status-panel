#!/usr/bin/env python3
"""Syntax-check the proposed FreeRTOS snapshot mailbox with pinned Xtensa."""

import argparse
import hashlib
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "include"
HEADER = STAGED / "usp_lcd_freertos_mailbox.h"


def get_pinned_command():
    """Load the target options from the validated ESP32-S3 QA compile DB."""
    tool = ROOT / "tests/mains-color-xtensa-syntax.py"
    spec = importlib.util.spec_from_file_location("xtensa_gate", tool)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compile_command()


def target_compile():
    """Exercise FreeRTOS spinlock calls using the real ESP-IDF headers."""
    digest = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    directory, base = get_pinned_command()
    with TemporaryDirectory(prefix="usp-freertos-mailbox-target-") as folder:
        source = Path(folder) / "mailbox-target.cpp"
        source.write_text(
            '#include "usp_lcd_freertos_mailbox.h"\n'
            'void check_target_mailbox() {\n'
            '  usp::LcdTaskSnapshot snapshot;\n'
            '  usp::LcdSnapshotMailbox mailbox;\n'
            '  char text[48]{};\n'
            '  snapshot.accept_page(1);\n'
            '  (void)mailbox.publish(snapshot);\n'
            '  (void)mailbox.copy(text, sizeof(text));\n'
            '}\n'
        )
        command = list(base)
        command[command.index("-c") + 1] = str(source)
        command.remove("-c")
        where = command.index("-o")
        del command[where:where + 2]
        command.extend(["-I", str(STAGED), "-I", str(ROOT / "include"),
                        "-fsyntax-only", "-Werror"])
        result = subprocess.run(command, cwd=directory, text=True,
                                capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr[-3500:])
    if hashlib.sha256(HEADER.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Mailbox changed during target check")


def main():
    """Check FreeRTOS target syntax only, without a firmware binary."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    target_compile()
    logger.info("LCD_FREERTOS_MAILBOX_XTENSA_SYNTAX=PASS no_binary=True")


if __name__ == "__main__":
    main()
