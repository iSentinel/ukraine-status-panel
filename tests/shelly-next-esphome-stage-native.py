#!/usr/bin/env python3
"""Validate candidate-only ESPHome schema and ESP32-S3 C++ source."""

import argparse
import json
from pathlib import Path
import shlex
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "firmware/shelly-next-stage-qa.yaml"
SOURCE = (ROOT / "prototypes/shelly-multimodel/esp_component/"
          "usp_shelly_next/shelly_next_client.cpp")
DB = (ROOT / "firmware/.esphome/build/ukraine-status-panel/build/"
      "compile_commands.json")
ESPHOME = Path("/opt/esphome-2026.10.2/bin/esphome")


def validate_schema():
    """Require disabled valid config and reject opt-in at schema level."""
    good = subprocess.run([str(ESPHOME), "config", str(YAML)],
                          capture_output=True, text=True, timeout=60)
    assert good.returncode == 0, good.stderr[-1500:]
    altered = YAML.read_text().replace("enabled: false", "enabled: true", 1)
    assert altered != YAML.read_text()
    with NamedTemporaryFile(mode="w", suffix=".yaml",
                            dir=YAML.parent, delete=True) as temp:
        temp.write(altered)
        temp.flush()
        bad = subprocess.run([str(ESPHOME), "config", temp.name],
                             capture_output=True, text=True, timeout=60)
    assert bad.returncode != 0
    assert "must remain disabled and unconfirmed" in (
        bad.stdout + bad.stderr)
    logger.info("SHELLY_NEXT_SCHEMA=PASS enabled=false enforced")


def compilation():
    """Reuse the stable build's exact Xtensa C++ flags and include paths."""
    items = json.loads(DB.read_text())
    chosen = [entry for entry in items if entry["file"].endswith(
        "/src/esphome/components/usp_shelly_em/shelly_em_client.cpp")]
    assert len(chosen) == 1
    entry = chosen[0]
    args = shlex.split(entry["command"])
    assert "xtensa-esp32s3-elf-g++" in Path(args[0]).name
    index = args.index("-c")
    args[index + 1] = str(SOURCE)
    if "-o" in args:
        index = args.index("-o")
        del args[index:index + 2]
    args.extend(["-I" + str(SOURCE.parent), "-Werror"])
    return args, entry["directory"]


def validate_xtensa_object():
    """Compile an ephemeral ELF without linking or flashing any target."""
    arguments, directory = compilation()
    with TemporaryDirectory(prefix="usp-shelly-next-xtensa-") as temp:
        output = Path(temp) / "shelly-next-client.o"
        cmd = arguments + ["-o", str(output)]
        subprocess.run(cmd, cwd=directory, check=True, timeout=120)
        data = output.read_bytes()
        assert data[:4] == bytes((127, 69, 76, 70))
        logger.info("SHELLY_NEXT_XTENSA_OBJECT=PASS bytes={}", len(data))


def main():
    """Validate the real stage component; no firmware output or OTA."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validate_schema()
    validate_xtensa_object()


if __name__ == "__main__":
    main()
