#!/usr/bin/env python3
"""Check exact generated .458 Room palette C++ under ESP32-S3 syntax-only."""

import argparse
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILDS = ROOT / "firmware/.esphome/.esphome/build"
NEW = BUILDS / "usp-room-palette-pilot-preview-0-115-458"
PINNED = {
    "firmware/ukraine-status-panel-room-palette-pilot-preview-0.115.458-dev.yaml":
        "2f13b86e1680ce554cfa0ea3d880b6b586b0bc9f367ad800c2ee62cdff13049a",
    "src/main.cpp": "3d585076c79b0c3e262d109b8d3c30e0032f1fd30b82f852ecc12ccad19019d7",
    "src/usp_ui_room_quality_palette458.h":
        "9061ffbb516c9926f59c2474d134934fff909c7cea761611d1482ad85b83b924",
    "src/usp_power_atomic_text457.h":
        "787c9759538a48b9337b3ed3c385936f0ca57113c1acc1920cc10f905c49bb07",
    "src/usp_ui_power_quality_palette457.h":
        "a45278bdbfe194241fb3eecf4b1ea54a01b6a9dd9732d2f3186e9a8f84ac8aa5",
    "src/esphome/components/usp_outage/outage_client.cpp":
        "497a234b00bd4e701ee5ea4a717e81ced6c1df30fd99805b66153492cf0339df",
}


def host_gate():
    """Reuse validated prior Xtensa graph translation and negative source tests."""
    path = ROOT / "tests/r43317-457-generated-xtensa-native.py"
    spec = importlib.util.spec_from_file_location("r43317_458_engine", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.NEW = NEW
    module.PINS = dict(PINNED)
    return module


def validate_room(module) -> None:
    """Require both generated and original new headers, and three LCD consumers."""
    header = ROOT / "include/usp_ui_room_quality_palette458.h"
    expected = PINNED["src/usp_ui_room_quality_palette458.h"]
    if module.digest(header) != expected:
        raise ValueError("Original Room palette source changed")
    main = (NEW / "src/main.cpp").read_text()
    markers = (
        "usp_ui_room_quality_palette458::temperature(cached)",
        "usp_ui_room_quality_palette458::humidity(cached)",
        "usp_ui_room_quality_palette458::status(health)",
    )
    for marker in markers:
        active = [line for line in main.splitlines()
                  if marker in line and not line.lstrip().startswith("//")]
        if len(active) != 1:
            raise ValueError("Expected exactly one actual Room palette consumer")


def main() -> None:
    """Save optional non-production .458 syntax and negative proof receipt."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and (args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Output must be a new file in existing directory")
    gate = host_gate()
    gate.validate()
    validate_room(gate)
    units = [gate.target("esphome/components/usp_outage/outage_client.cpp"),
             gate.target("main.cpp")]
    if gate.mutations() != 8:
        raise ValueError("Generated .458 source or graph mutation accepted")
    data = {
        "status": "GENERATED458_TARGET_XTENSA_SYNTAX_PASS_NO_BINARY",
        "source_version": "0.115.458-dev",
        "sha_pins": PINNED,
        "units": units,
        "rejected_mutations": 8,
        "independent_458_compiler_graph": False,
        "new_elf_factory_ota": False,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }
    if args.output:
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
    logger.info("R43317_GENERATED458=XTENSA_SYNTAX_PASS "
                "units=2 mutations=8 build=NO ota=0")


if __name__ == "__main__":
    main()
