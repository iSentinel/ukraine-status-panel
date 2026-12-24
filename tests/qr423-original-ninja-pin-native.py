#!/usr/bin/env python3
"""Reject QR423 regenerated graphs and unsafe source substitutions."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/verify-qr423-original-ninja.py"
CURRENT = ROOT / ("firmware/.esphome/.esphome/build/"
                  "usp-qr-webui-preview-0-115-423/build/.ninja_deps")


def module():
    """Import the fixed historical hash verifier without running its CLI."""
    spec = importlib.util.spec_from_file_location("qr423_pin", TOOL)
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


def file_cases(tool, directory: Path) -> None:
    """Test real file, symlink, missing, and altered byte constraints."""
    good = directory / "index"
    good.write_bytes(b"known original bytes for synthetic unit test")
    pin = sha256(good.read_bytes()).hexdigest()
    original = tool.ORIGINAL_PIN
    try:
        tool.ORIGINAL_PIN = pin
        assert tool.evaluate(good)["original_index_hash_match"] is True
        good.write_bytes(good.read_bytes() + b"mutated")
        assert tool.evaluate(good)["original_index_hash_match"] is False
    finally:
        tool.ORIGINAL_PIN = original
    link = directory / "link"
    link.symlink_to(good)
    assert tool.evaluate(link)["original_index_hash_match"] is False
    assert tool.evaluate(directory / "absent")["original_index_hash_match"] is False


def original_source_case(tool) -> None:
    """Current regenerated graph must never impersonate historical bytes."""
    assert tool.ORIGINAL_PIN == (
        "d2305e2b56f032b2b8f94a81b7f5c07f62425d9e045f8369edad8f4973bbe082")
    actual = tool.evaluate(CURRENT)
    if (actual["status"] != "NINJA_INDEX_HASH_MISMATCH"
            or actual["original_index_hash_match"]
            or actual["release_go"]):
        raise ValueError("Regenerated .423 graph accepted as original")


def command_case() -> None:
    """CLI must refuse current regenerated graph and still show help."""
    help_run = subprocess.run(
        [sys.executable, str(TOOL), "--help"],
        text=True, capture_output=True, timeout=15)
    if help_run.returncode or "--candidate" not in help_run.stdout:
        raise ValueError("QR423 verifier CLI help missing")
    actual = subprocess.run(
        [sys.executable, str(TOOL), "--candidate", str(CURRENT)],
        text=True, capture_output=True, timeout=15)
    if actual.returncode != 3:
        raise ValueError("Regenerated QR423 index incorrectly passed CLI")


def main() -> None:
    """Exercise hash proof and non-deployment requirements without build IO."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = module()
    original_source_case(tool)
    with TemporaryDirectory(prefix="qr423-original-pin-") as directory:
        file_cases(tool, Path(directory))
    command_case()
    logger.info("QR423_ORIGINAL_PIN_NATIVE=PASS 4_file_cases "
                "regenerated_rejected=1 help=1 ota=0")


if __name__ == "__main__":
    main()
