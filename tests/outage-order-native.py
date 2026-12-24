#!/usr/bin/env python3
"""Verify production outage order rules with exact ArduinoJson 7.4.3."""

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path.cwd() if Path("components/usp_outage").is_dir() else Path(__file__).resolve().parents[1]
METHODS = (
    "parse_day_", "parse_week_", "append_day_slot_",
    "append_mirror_status_", "parse_slot_type_", "parse_day_status_",
)


def method(text, name):
    """Copy the real method implementation through matching braces."""
    marker = "OutageClient::" + name + "("
    position = text.index(marker)
    start = text.rfind("\n", 0, position) + 1
    opening = text.index("{", position)
    depth = 1
    end = opening + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


def main():
    """Compile exact production methods offline, without network I/O."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path)
    args = parser.parse_args()
    stage = args.source_dir
    text = ((stage / "outage_client.cpp") if stage else
            (ROOT / "components/usp_outage/outage_client.cpp")).read_text()
    fixtures = stage if stage else ROOT / "tests/outage_order"
    source = (fixtures / "outage-order-native.cpp.in").read_text()
    source = source.replace("@METHODS@", "\n".join(
        method(text, name) for name in METHODS))
    component = ROOT / "components/usp_outage"
    dependency = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
                  "managed_components/bblanchon__arduinojson/src")
    if not (dependency / "ArduinoJson.h").is_file():
        raise RuntimeError("Production ArduinoJson dependency not found")
    with TemporaryDirectory(prefix="r433-outage-order-") as directory:
        src = Path(directory) / "order.cpp"
        binary = Path(directory) / "order"
        src.write_text(source)
        cmd = [shutil.which("g++") or "g++",
               "-std=c++17", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
               "-I", str(component), "-isystem", str(dependency),
               str(src), "-o", str(binary)]
        subprocess.run(cmd, check=True)
        proc = subprocess.run([str(binary)], capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stdout + proc.stderr)
        logger.info("{}", proc.stdout.strip())


if __name__ == "__main__":
    main()
