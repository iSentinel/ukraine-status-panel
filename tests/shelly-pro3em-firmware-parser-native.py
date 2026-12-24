#!/usr/bin/env python3
"""Compile and test verbatim parser functions from the .444 C++ component."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "components/usp_shelly_pro3em_strict/shelly_pro3em_client.cpp"
HEADER = ROOT / "components/usp_shelly_pro3em_strict/shelly_pro3em_client.h"
HARNESS = ROOT / "tests/shelly-pro3em-firmware-parser-native.cpp"
JSON = Path(os.environ.get(
    "USP_ARDUINOJSON_INCLUDE",
    ROOT / "firmware/.esphome/.esphome/build/usp-pro3em-preview-0-115-444/"
    "managed_components/bblanchon__arduinojson/src"))


def extracted_code() -> str:
    """Preserve actual firmware structs and parser functions without edits."""
    source = CPP.read_text()
    header = HEADER.read_text()
    before = header.index("struct EmPhase {")
    after = header.index("\n};", before) + 3
    start = source.index("struct JsonKeyScope {")
    end = source.index("\n}  // namespace", start)
    if any(name not in source[start:end] for name in
           ("parse_three_phase(", "verified_identity(", "parse_phase(")):
        raise ValueError("Actual firmware parser cannot be extracted")
    return header[before:after] + "\n" + source[start:end]


def standalone_source() -> str:
    """Use the same ArduinoJson API as the embedded ESPHome parser."""
    preface = """
#define ARDUINOJSON_ENABLE_STD_STRING 1
#include <ArduinoJson.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <string>
#include <string_view>
#include <vector>

namespace json {
JsonDocument parse_json(const std::string &text) {
    JsonDocument result;
    if (deserializeJson(result, text)) return JsonDocument{};
    return result;
}
}
"""
    return preface + extracted_code() + "\n" + HARNESS.read_text()


def compile_and_run() -> str:
    """Build with UBSan and execute only temporary host code."""
    if not (JSON / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson not available")
    compiler = shutil.which("g++")
    if not compiler:
        raise RuntimeError("C++ compiler not available")
    with TemporaryDirectory(prefix="usp-pro3em-real-parser-") as directory:
        path = Path(directory)
        source = path / "parser.cpp"
        binary = path / "parser-test"
        source.write_text(standalone_source())
        args = [
            compiler, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-Wno-error=maybe-uninitialized",
            "-isystem", str(JSON), str(source), "-o", str(binary),
        ]
        compiled = subprocess.run(
            args, check=False, capture_output=True, text=True, timeout=110)
        if compiled.returncode != 0:
            raise RuntimeError("C++ compile failed: " + compiled.stderr[-4800:])
        run = subprocess.run([str(binary)], check=True, capture_output=True,
                             text=True, timeout=45)
    return run.stdout.strip()


def main() -> None:
    """Never call Shelly, ESP32 APIs or any OTA endpoint."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    result = compile_and_run()
    if "PRO3EM_ACTUAL_FIRMWARE_PARSER_NATIVE=PASS" not in result:
        raise ValueError("Missing firmware parser QA marker")
    logger.info("{} device_contacted=0", result)


if __name__ == "__main__":
    main()
