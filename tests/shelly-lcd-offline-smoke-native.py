#!/usr/bin/env python3
"""Test local Shelly/LCD smoke runner failure and timeout behavior."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/shelly-lcd-offline-smoke.py"


def load():
    """Load the script without executing its CLI."""
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = spec_from_file_location("usp_offline_smoke", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_fail_closed(module):
    """Any subprocess failure must make the whole offline suite FAIL."""
    def fake(name, args):
        """Simulate one failed test with harmless local metadata."""
        return {"test": name, "result": "FAIL" if name ==
                "mains-header-native.py" else "PASS", "exit": 1,
                "elapsed_s": 0, "output_tail": "synthetic"}
    with patch.object(module, "run_test", side_effect=fake):
        report = module.execute(None)
    assert report["status"] == "FAIL"
    assert report["passed"] == report["total"] - 1


def validate_timeout(module):
    """A hung test becomes FAIL after the per-test deadline."""
    with patch.object(module, "capture", return_value=(-9, "timeout")):
        result = module.run_test("mains-header-native.py", ())
    assert result["result"] == "FAIL" and result["exit"] == 124


def validate_report(module):
    """Local evidence is written once and not silently overwritten."""
    with TemporaryDirectory(prefix="usp-offline-smoke-native-") as folder:
        path = Path(folder) / "check.jsonl"
        def fake(name, args):
            """Return a deterministic PASS from the synthetic runner."""
            return {"test": name, "result": "PASS", "exit": 0,
                    "elapsed_s": 0, "output_tail": "synthetic"}
        with patch.object(module, "run_test", side_effect=fake):
            report = module.execute(path)
        assert report["status"] == "PASS" and path.is_file()
        assert len(path.read_text().splitlines()) == len(module.TESTS) + 1


def main():
    """Check synthetic suite pass/fail and timeout paths."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    validate_fail_closed(module)
    validate_timeout(module)
    validate_report(module)
    logger.info("SHELLY_LCD_OFFLINE_SMOKE_NATIVE=PASS cases=3")


if __name__ == "__main__":
    main()
