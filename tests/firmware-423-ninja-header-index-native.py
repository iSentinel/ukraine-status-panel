#!/usr/bin/env python3
"""Negative tests for QR423 saved Ninja header metadata source audit."""

import argparse
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/firmware-423-ninja-header-index.py"


def load():
    """Import read-only Ninja metadata inspector, not its command line."""
    spec = importlib.util.spec_from_file_location("qr423ninja", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(action):
    """Fail if a bad provenance record is silently accepted."""
    try:
        action()
    except (ValueError, OSError):
        return 1
    raise AssertionError("Invalid Ninja provenance passed")


def fake_index(module):
    """Reject an altered index hash without rewriting the original file."""
    original = module.digest

    def digest(path):
        """Return intentionally incorrect digest for the Ninja index."""
        if path.name == ".ninja_deps":
            return "f" * 64
        return original(path)

    try:
        module.digest = digest
        return reject(module.read_index)
    finally:
        module.digest = original


def missing_tool(module):
    """Reject missing Ninja without changing installed toolchains."""
    original = module.NINJA
    try:
        module.NINJA = Path("/tmp/qr423-intentionally-missing-ninja")
        return reject(module.read_index)
    finally:
        module.NINJA = original


def main():
    """Validate actual preserved data and test deliberate tampering."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    result = module.inspect()
    assert result["compiled_objects"] == 1628
    assert result["dependency_edges"] == 166120
    assert result["unique_header_paths"] == 4277
    assert result["missing_header_paths"] == 0
    assert result["formal_release_accepted"] is False
    count = 1 + fake_index(module) + missing_tool(module)
    count += reject(lambda: module.group(Path("/tmp/untrusted.hpp")))
    previous = module.EXPECTED
    try:
        module.EXPECTED = {"generated_tree": 0}
        count += reject(module.inspect)
    finally:
        module.EXPECTED = previous
    logger.info("QR423_NINJA_HEADERS_NATIVE=PASS cases={} "
                "build=0 ota=0 device_contact=False", count)


if __name__ == "__main__":
    main()
