#!/usr/bin/env python3
"""Negative QA for QR423 passive RGB probe numeric and action safety."""

import argparse
import ast
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/qr423-postpower-readonly.py"


def load_probe():
    """Import the probe without executing its Native API client."""
    spec = importlib.util.spec_from_file_location("qr423probe", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    """Validate rejected counters and that API calls are never present."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_probe()
    checks = (
        ("RGB Late Frame Confirmations", -1, None),
        ("RGB Hard Restart Attempts", 0.1, None),
        ("LCD Logical Page Index", 128, None),
        ("Uptime", -1, None),
        ("RGB Hard Restart Attempts", float("nan"), None),
        ("RGB Hard Restart Attempts", True, None),
        ("RGB Hard Restart Attempts", "0", None),
        ("RGB Hard Restart Attempts", 0, 0.0),
        ("LCD Logical Page Index", 10, 10.0),
        ("Uptime", 17.5, 17.5),
    )
    for name, value, expected in checks:
        assert module.good_number(name, value) == expected
    parsed = ast.parse(SOURCE.read_text())
    names = {node.attr for node in ast.walk(parsed)
             if isinstance(node, ast.Attribute)}
    forbidden = {"execute_service", "call_service", "write_register",
                 "ota", "reboot", "disconnect_wifi"}
    assert not (names & forbidden)
    assert set(module.REQUIRED).issubset(module.NAMES)
    logger.info("QR423_PASSIVE_NATIVE=PASS cases={} api_actions=0",
                len(checks) + 2)


if __name__ == "__main__":
    main()
