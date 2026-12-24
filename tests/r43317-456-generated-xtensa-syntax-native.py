#!/usr/bin/env python3
"""Validate exact generated .456 C++ with original .453 ESP-IDF syntax flags."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import subprocess

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BUILDS = ROOT / "firmware/.esphome/.esphome/build"
OLD = BUILDS / "usp-outage-date-safe-preview-0-115-453"
NEW = BUILDS / "usp-power-view-full-preview-0-115-456"
PINS = {
    "firmware/ukraine-status-panel-power-view-full-preview-0.115.456-dev.yaml":
        "feedcbe7ec1765d96dd0ce291b1a39b697fcdd7ff968aaf8c2009a9412398998",
    "src/main.cpp": "0f08b26551f9e213e144a170dd34c8c020200b7d7fae52d90965f7716ee51c56",
    "src/esphome/components/usp_outage/outage_client.cpp":
        "497a234b00bd4e701ee5ea4a717e81ced6c1df30fd99805b66153492cf0339df",
    "src/esphome/components/usp_outage/outage_client.h":
        "7dc58bc42e4e909cae0faf66bb160417195edfd7f6e11b18762db9b5c95432ee",
}
DB_SHA = "859f2a3fe536ac22e9a9e716eda2e9f82ef4004d53bf1784ea4c9ee0f0307de9"


def digest(path: Path) -> str:
    """Read a source in bounded chunks for independent SHA verification."""
    value = sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def attest_source() -> dict:
    """Require the exact generated files and original pinned .453 graph."""
    checks = {}
    for name, expected in PINS.items():
        path = ROOT / name if name.startswith("firmware/") else NEW / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError("Code generation source mismatch: " + name)
        checks[name] = expected
    main = (NEW / "src/main.cpp").read_text()
    if main.count("outage_client->power_view_frame()") != 2:
        raise ValueError("Missing coherent Home/Power generated bindings")
    if "#include \"usp_power_atomic_text456.h\"" not in main:
        raise ValueError("New Power label helper is not generated")
    for name in ("outage_client.cpp", "outage_client.h"):
        generated = NEW / "src/esphome/components/usp_outage" / name
        staged = ROOT / "migrations/r43305-power-view456/components/usp_outage" / name
        if digest(generated) != digest(staged):
            raise ValueError("PowerViewFrame implementation not in generated tree")
    return checks


def command_for(filename: str) -> tuple:
    """Translate one preserved .453 compiler entry to syntax-only .456."""
    database = OLD / "build/compile_commands.json"
    if digest(database) != DB_SHA:
        raise ValueError("Old compiler command graph SHA drifted")
    records = json.loads(database.read_text())
    matches = [r for r in records if r["file"].endswith("/" + filename)]
    if len(matches) != 1:
        raise ValueError("Ambiguous .453 compilation unit: " + filename)
    record = matches[0]
    args = shlex.split(record["command"])
    if args[-4] != "-o" or args[-2] != "-c":
        raise ValueError("Unexpected compiler command output flags")
    if args[-1] != record["file"] or not Path(args[0]).is_file():
        raise ValueError("Missing trusted compiler or unit")
    source = NEW / "src" / filename
    args = [args[0], "-I" + str(NEW / "src")] + args[1:-4]
    args += ["-fsyntax-only", "-fdiagnostics-color=never", str(source)]
    if "-c" in args or "-o" in args:
        raise ValueError("Syntax-only QA cannot produce binary files")
    return args, record["directory"]


def syntax_check(filename: str) -> dict:
    """Run target Xtensa C++ syntax without compiler or linker outputs."""
    args, directory = command_for(filename)
    completed = subprocess.run(args, cwd=directory, capture_output=True,
                               text=True, timeout=130)
    if completed.returncode:
        raise ValueError("Xtensa C++ error: " + completed.stderr[-1600:])
    return {
        "unit": filename,
        "syntax_pass": True,
        "warnings": completed.stderr.count("warning:"),
        "diagnostics_sha256": sha256(completed.stderr.encode()).hexdigest(),
        "object_files_generated": 0,
    }


def main() -> None:
    """Save optional immutable result without touching the panel or old builds."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output is not None and (
            args.output.exists() or not args.output.parent.is_dir()):
        parser.error("Output file must be new in existing directory")
    sources = attest_source()
    units = [syntax_check("esphome/components/usp_outage/outage_client.cpp"),
             syntax_check("main.cpp")]
    result = {
        "status": "EXACT456_GENERATED_XTENSA_SYNTAX_PASS_NO_BINARY",
        "source_pins": sources,
        "baseline_453_compiler_db_sha256": DB_SHA,
        "units": units,
        "independent_456_build_graph": False,
        "full_xtensa_binary_build": False,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }
    if args.output:
        with os.fdopen(os.open(args.output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as output:
            json.dump(result, output, indent=2)
            output.write("\n")
    logger.info("R43317_XTENSA456=SYNTAX_PASS generated_cpp=2 "
                "binary=0 ota=0 independent_build=NO")


if __name__ == "__main__":
    main()
