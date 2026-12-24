#!/usr/bin/env python3
"""Check future LVGL task ownership guard using pinned ESP32-S3 compiler."""

import argparse
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
STAGED = ROOT / "include"
HEADER = STAGED / "usp_lcd_task_owner_guard.h"


def compile_target():
    """Verify real FreeRTOS task handle and bounded object layout."""
    original = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    path = ROOT / "tests/mains-color-xtensa-syntax.py"
    spec = spec_from_file_location("pinned_xtensa", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    directory, args = module.compile_command()
    with TemporaryDirectory(prefix="usp-task-owner-target-") as folder:
        source = Path(folder) / "owner-guard.cpp"
        source.write_text(
            '#include "usp_lcd_task_owner_guard.h"\n'
            '#include <type_traits>\n'
            'static_assert(sizeof(usp::LcdGuardedPagePublisher) <= 256);\n'
            'static_assert(!std::is_copy_constructible<\n'
            '    usp::LcdGuardedPagePublisher>::value);\n'
            'void check_owner_guard() {\n'
            '  usp::LcdGuardedPagePublisher value;\n'
            '  char text[48]{};\n'
            '  (void)value.bind_current_task();\n'
            '  (void)value.show(1);\n'
            '  (void)value.read(text, sizeof(text));\n'
            '}\n')
        args[args.index("-c") + 1] = str(source)
        args.remove("-c")
        offset = args.index("-o")
        del args[offset:offset + 2]
        args.extend(["-I", str(STAGED), "-I", str(ROOT / "include"),
                     "-fsyntax-only", "-Werror"])
        result = subprocess.run(args, cwd=directory, text=True,
                                capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr[-2800:])
    if hashlib.sha256(HEADER.read_bytes()).hexdigest() != original:
        raise RuntimeError("Guard source changed during target check")


def main():
    """Run syntax-only target QA and standard -h/--help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compile_target()
    logger.info("LVGL_TASK_OWNER_GUARD_XTENSA=PASS bounded_size=True")


if __name__ == "__main__":
    main()
