#!/usr/bin/env python3
"""Attest .457 generated Power C++ and run output-free target Xtensa syntax."""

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
NEW = BUILDS / "usp-power-style-pilot-preview-0-115-457"
DB_SHA = "859f2a3fe536ac22e9a9e716eda2e9f82ef4004d53bf1784ea4c9ee0f0307de9"
PINS = {
    "firmware/ukraine-status-panel-power-style-pilot-preview-0.115.457-dev.yaml":
        "b3623a2f555d235003787edad2e655167ee13789211e796d9efaccee9a8d7d10",
    "src/main.cpp": "dcbf0b8631fe0fbed132807f82d535771e100c2daa9a57c93d3cf4ee7731d0df",
    "src/usp_power_atomic_text457.h":
        "787c9759538a48b9337b3ed3c385936f0ca57113c1acc1920cc10f905c49bb07",
    "src/usp_ui_power_quality_palette457.h":
        "a45278bdbfe194241fb3eecf4b1ea54a01b6a9dd9732d2f3186e9a8f84ac8aa5",
    "src/esphome/components/usp_outage/outage_client.cpp":
        "497a234b00bd4e701ee5ea4a717e81ced6c1df30fd99805b66153492cf0339df",
}


def digest(path: Path) -> str:
    """Hash one source in bounded chunks without changing it."""
    value = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def validate() -> None:
    """Bind candidate YAML, generated C++ and exact style helper source."""
    for name, expected in PINS.items():
        path = ROOT / name if name.startswith("firmware/") else NEW / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError("Exact .457 generated source SHA changed: " + name)
    for title in ("usp_power_atomic_text457.h",
                  "usp_ui_power_quality_palette457.h"):
        if digest(ROOT / "include" / title) != digest(NEW / "src" / title):
            raise ValueError("Generated palette is not the approved local file")
    main = (NEW / "src/main.cpp").read_text()
    if main.count("outage_client->power_view_frame()") != 2:
        raise ValueError("Home and Power do not share atomic view semantics")
    if "usp_power_atomic_text457::provider_color(view)" not in main:
        raise ValueError("New named quality color is unused in generated UI")


def compiler_command(filename: str) -> tuple:
    """Translate one trusted .453 command to output-free .457 syntax checking."""
    database = OLD / "build/compile_commands.json"
    if digest(database) != DB_SHA:
        raise ValueError("Trusted prior IDF compiler graph changed")
    matches = [
        item for item in json.loads(database.read_text())
        if item["file"].endswith("/" + filename)
    ]
    if len(matches) != 1:
        raise ValueError("Missing exact Xtensa compilation unit")
    item = matches[0]
    args = shlex.split(item["command"])
    if args[-4] != "-o" or args[-2] != "-c" or args[-1] != item["file"]:
        raise ValueError("Unexpected target output command")
    command = [args[0], "-I" + str(NEW / "src")]
    command += args[1:-4] + ["-fsyntax-only", "-fdiagnostics-color=never",
                            str(NEW / "src" / filename)]
    if "-o" in command or "-c" in command:
        raise ValueError("Syntax-only test cannot produce firmware objects")
    return command, item["directory"]


def target(filename: str) -> dict:
    """Check actual Xtensa C++ with no generated object or firmware binary."""
    command, folder = compiler_command(filename)
    result = subprocess.run(command, cwd=folder, capture_output=True,
                            text=True, timeout=125)
    if result.returncode:
        raise RuntimeError("Exact target C++ error: " + result.stderr[-1100:])
    return {
        "filename": filename,
        "syntax_pass": True,
        "warning_count": result.stderr.count("warning:"),
        "diagnostic_sha256": sha256(result.stderr.encode()).hexdigest(),
        "object_file_written": False,
    }


def reject(action) -> int:
    """An explicit failure proves a mutation is denied."""
    try:
        action()
    except (ValueError, KeyError):
        return 1
    raise AssertionError("Invalid generated .457 proof was accepted")


def mutations() -> int:
    """Reject five false source SHAs plus wrong graph and compile unit."""
    count = 0
    for name, original in list(PINS.items()):
        PINS[name] = "0" * 64
        try:
            count += reject(validate)
        finally:
            PINS[name] = original
    global DB_SHA
    original_graph = DB_SHA
    DB_SHA = "0" * 64
    try:
        count += reject(lambda: compiler_command("main.cpp"))
    finally:
        DB_SHA = original_graph
    count += reject(lambda: compiler_command("not-a-file.cpp"))
    return count


def main() -> None:
    """Produce an optional immutable QA receipt, never a flashed release."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    opts = parser.parse_args()
    if opts.output and (opts.output.exists() or not opts.output.parent.is_dir()):
        parser.error("Output file must be new in an existing directory")
    validate()
    units = [target("esphome/components/usp_outage/outage_client.cpp"),
             target("main.cpp")]
    if mutations() != 7:
        raise ValueError("Target source mutations were not all rejected")
    receipt = {
        "status": "GENERATED457_XTENSA_SYNTAX_PASS_NO_FIRMWARE_BUILD",
        "candidate": "0.115.457-dev",
        "pins": PINS,
        "baseline_453_compiler_graph_sha256": DB_SHA,
        "syntax_units": units,
        "rejected_mutations": 7,
        "independent_457_build_graph": False,
        "new_elf_factory_ota": False,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }
    if opts.output:
        with os.fdopen(os.open(opts.output, os.O_WRONLY | os.O_CREAT |
                              os.O_EXCL, 0o600), "w") as stream:
            json.dump(receipt, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    logger.info("R43317_GENERATED457_XTENSA=PASS units=2 "
                "mutations=7 full_build=NO ota=0")


if __name__ == "__main__":
    main()
