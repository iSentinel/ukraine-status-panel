#!/usr/bin/env python3
"""Type-check the staged LCD QA telemetry accessor with ESP32-S3 Xtensa."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "firmware/.esphome/build/usp-panel-lcd-health-qa"
DB = BUILD / "build/compile_commands.json"
IMAGE = BUILD / "build/firmware.ota.bin"


def compiler_flags():
    """Extract the same ESP-IDF flags as the generated LVGL module."""
    entries = json.loads(DB.read_text())
    matches = [item for item in entries if item["file"].endswith(
        "/src/esphome/components/lvgl/lvgl_esphome.cpp")]
    if len(matches) != 1:
        raise ValueError("Expected exactly one generated LVGL command")
    args = shlex.split(matches[0]["command"])
    if "xtensa-esp32s3-elf-g++" not in Path(args[0]).name:
        raise ValueError("Expected an ESP32-S3 Xtensa compiler")
    return matches[0]["directory"], args


def verify_accessor():
    """Compile only the accessor type, leaving all binaries unchanged."""
    directory, args = compiler_flags()
    before = hashlib.sha256(IMAGE.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="usp-lcd-qa-telemetry-") as folder:
        snippet = Path(folder) / "telemetry.cpp"
        snippet.write_text(
            '#include "esphome/components/lvgl/lvgl_esphome.h"\n'
            '#include <type_traits>\n#include <utility>\n'
            'using Panel = esphome::lvgl::LvglComponent;\n'
            'using Snapshot = usp_lcd_stage::RefreshHealthSnapshot;\n'
            'static_assert(std::is_same_v<decltype(\n'
            '    std::declval<const Panel &>().qa_refresh_health()),\n'
            '    Snapshot>);\n'
            'void inspect(const Panel &panel) {\n'
            '  const auto snap = panel.qa_refresh_health();\n'
            '  volatile float completed = float(snap.completed_renders);\n'
            '  (void)completed;\n}\n'
        )
        idx = args.index("-c")
        args[idx:idx + 2] = ["-fsyntax-only", str(snippet)]
        idx = args.index("-o")
        del args[idx:idx + 2]
        result = subprocess.run(
            args, cwd=directory, capture_output=True, text=True,
            timeout=100, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr[-2500:])
    if hashlib.sha256(IMAGE.read_bytes()).hexdigest() != before:
        raise RuntimeError("QA binary was changed by type check")
    return before


def main():
    """Require the real target compiler, no linking or device access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    digest = verify_accessor()
    logger.info("LCD_QA_TELEMETRY_XTENSA=PASS sha_unchanged={} "
                "no_firmware_image", digest)


if __name__ == "__main__":
    main()
