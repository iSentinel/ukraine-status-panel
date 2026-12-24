#!/usr/bin/env python3
"""Confirm generated exact .456 source and compiler graph fail closed."""

import argparse
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "tests/r43317-456-generated-xtensa-syntax-native.py"


def module():
    """Load pure source and command guards without starting the compiler."""
    spec = importlib.util.spec_from_file_location("codegen456_gate", GATE)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def reject(action) -> int:
    """Treat only an explicit policy failure as mutation rejection."""
    try:
        action()
    except (ValueError, KeyError):
        return 1
    raise AssertionError("Unsafe generated source or command was accepted")


def mutations(gate) -> int:
    """Reject four source hashes, a wrong graph and a missing compile unit."""
    tests = 0
    for name, expected in list(gate.PINS.items()):
        gate.PINS[name] = "0" * 64
        try:
            tests += reject(gate.attest_source)
        finally:
            gate.PINS[name] = expected
    original_db = gate.DB_SHA
    gate.DB_SHA = "0" * 64
    try:
        tests += reject(lambda: gate.command_for("main.cpp"))
    finally:
        gate.DB_SHA = original_db
    tests += reject(lambda: gate.command_for("missing.cpp"))
    return tests


def main() -> None:
    """Report no writes, no OTA and fail-closed generated graph contracts."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = module()
    checks = gate.attest_source()
    if len(checks) != 4:
        raise ValueError("Required generated source attestations missing")
    for name in ("main.cpp", "esphome/components/usp_outage/outage_client.cpp"):
        args, directory = gate.command_for(name)
        if not Path(directory).is_dir() or "-fsyntax-only" not in args:
            raise ValueError("A target compilation may emit binary output")
    count = mutations(gate)
    if count != 6:
        raise ValueError("Generated source negative coverage incomplete")
    logger.info("R43317_CODEGEN456_GUARD=PASS source_pins=4 "
                "compiler_db=1 mutants={} ota=0", count)


if __name__ == "__main__":
    main()
