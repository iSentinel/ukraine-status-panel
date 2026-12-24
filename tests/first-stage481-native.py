#!/usr/bin/env python3
"""Check the .481 fixes in .483: alerts first, map order, Shelly and labels.

Needs g++. The Shelly part also needs the ArduinoJson sources: set
USP_ARDUINOJSON_INCLUDE to their src folder. No device or network is used.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
PROFILE = ROOT / ("firmware/ukraine-status-panel-features-"
                  "preview-0.115.483-dev.yaml")
SHELLY = ROOT / "migrations/review467/components/usp_shelly_pro3em_edge"
RESTORED = {
    "web_shelly_enabled": "restore_mode: RESTORE_DEFAULT_OFF",
    "web_shelly_host": "restore_value: true",
    "web_shelly_port": "restore_value: true",
    "web_shelly_password": "restore_value: true",
    "web_shelly_mains_channel": "restore_value: true",
    "web_shelly_phases": "restore_value: true",
}


# The map header only passes this type around, so an empty model is enough.
IMAGE_STUB = """#pragma once
namespace esphome::image {
struct Pixel { bool is_on() const { return false; } };
struct Image { Pixel get_pixel(int, int) const { return {}; } };
}  // namespace esphome::image
using namespace esphome;
"""


def method(path: str, signature: str) -> str:
    """Copy one function from a firmware source without changes."""
    text = (ROOT / path).read_text()
    start = text.index(signature)
    return text[start:text.index("\n}\n", start) + 3]


def run(source: str, flags: list[str]) -> None:
    """Compile with memory checks and run the program."""
    with TemporaryDirectory(prefix="usp-stage481-") as directory:
        path = Path(directory) / "test.cpp"
        binary = Path(directory) / "test"
        path.write_text(source)
        stub = Path(directory) / "esphome/components/image/image.h"
        stub.parent.mkdir(parents=True)
        stub.write_text(IMAGE_STUB)
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-I", directory, *flags, str(path), "-o", str(binary)],
            check=True)
        result = subprocess.run(
            [str(binary)], check=True, capture_output=True, text=True)
    logger.info("{}", result.stdout.strip())


def check_helpers() -> None:
    """Test the new headers and the real order of NEPTUN requests."""
    methods = method("components/usp_neptun/neptun_client.cpp",
                     "bool NeptunClient::fetch_snapshot_(")
    template = (TESTS / "first-stage481-native.cpp").read_text()
    source = template.replace("\nMETHODS\n",
                              '\nstatic const char *TAG = "";\n' + methods)
    run(source, ["-I", str(ROOT / "include"), "-Wno-unused-variable"])


def check_parser() -> None:
    """Test the Shelly parser exactly as it is built into the firmware."""
    spec = importlib.util.spec_from_file_location(
        "parser", TESTS / "shelly-pro3em-firmware-parser-native.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CPP = SHELLY / "shelly_pro3em_client.cpp"
    module.HEADER = SHELLY / "shelly_pro3em_client.h"
    module.HARNESS = TESTS / "first-stage481-parser.cpp"
    include = os.environ.get("USP_ARDUINOJSON_INCLUDE", str(module.JSON))
    finder = ('#include "meter_finder.h"\n'
              "using namespace esphome::usp_shelly_pro3em_edge;\n")
    run(finder + module.standalone_source(),
        ["-I", str(SHELLY), "-isystem", include])


def check_profile() -> None:
    """Shelly settings must survive a reboot in the .483 profile."""
    text = PROFILE.read_text()
    for name, setting in RESTORED.items():
        start = text.index(f"    id: {name}\n")
        item = text[start:text.index("\n  - platform:", start)]
        if setting not in item:
            raise ValueError(f"{name} is lost on reboot")
    logger.info("FIRST_STAGE481_PROFILE=PASS")


def main() -> None:
    """Run all offline checks."""
    argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    check_helpers()
    check_parser()
    check_profile()


if __name__ == "__main__":
    main()
