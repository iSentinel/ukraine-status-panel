#!/usr/bin/env python3
"""Validate selected-channel evidence from the read-only Shelly probe."""

import argparse
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import importlib.util
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tests/shelly-production-readback.py"


def load_module():
    """Load the hyphenated production readback as a Python module."""
    spec = importlib.util.spec_from_file_location(
        "shelly_readback", MODULE_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sample(module, channel="Channel 0"):
    """Return one complete connected read-only entity snapshot."""
    values = {name: 1.0 for name in module.MEASUREMENTS}
    values.update(
        {
            "Shelly Enabled": True,
            "Shelly Host": "192.0.2.179",
            "Shelly Port": 80.0,
            "Shelly Mains Channel": channel,
            "Shelly Status": "CONNECTED",
            "Shelly Endpoint": "192.0.2.179:80",
            "Shelly HTTP Status": "200",
            "Shelly CH0 Voltage": 211.2,
            "Shelly CH1 Voltage": 229.6,
        }
    )
    return values


def check_live_channels(module):
    """Verify Channel 0 and Channel 1 text selection and rounding."""
    values = sample(module)
    assert module.qualification(values, "192.0.2.179", 80)[0]
    result = module.header_expectation(values, "192.0.2.179", 80)
    assert result == (0, 211.2, "211V", True, "LIVE_SELECTED_CHANNEL")
    values = sample(module, "Channel 1")
    result = module.header_expectation(values, "192.0.2.179", 80)
    assert result == (1, 229.6, "230V", True, "LIVE_SELECTED_CHANNEL")
    return 2


def check_unavailable(module):
    """Verify offline, disabled, and invalid-channel handling."""
    values = sample(module)
    values["Shelly Status"] = "OFFLINE"
    result = module.header_expectation(values, "192.0.2.179", 80)
    assert result[2:] == ("--", False, "HEADER_INPUT_UNAVAILABLE")
    values = sample(module)
    values["Shelly Enabled"] = False
    result = module.header_expectation(values, "192.0.2.179", 80)
    assert result[2:] == ("--", False, "HEADER_INPUT_UNAVAILABLE")
    values = sample(module, "Channel 9")
    ok, reason = module.qualification(values, "192.0.2.179", 80)
    assert not ok and reason == "SHELLY_MAINS_CHANNEL_INVALID"
    result = module.header_expectation(values, "192.0.2.179", 80)
    assert result == (
        None,
        None,
        "--",
        False,
        "SHELLY_MAINS_CHANNEL_INVALID",
    )
    return 3


def check_version_override(module):
    """Ensure historical installed versions have an explicit strict override."""
    source = MODULE_PATH.read_text()
    assert '"--expected-version"' in source
    assert "expected_project_version=self.args.expected_version" in source
    common = (ROOT / "tests/history_native_api_common.py").read_text()
    assert "expected_project_version: str | None = None" in common
    assert "if wanted is None and config is not None:" in common
    return 1


def check_explicit_host_requirement():
    """Reject absent expected-host before any attempted device contact."""
    with TemporaryDirectory(prefix="usp-shelly-host-") as temp:
        report = Path(temp) / "no-host.json"
        env = dict(os.environ, USP_SHELLY_EXPECTED_HOST="")
        result = subprocess.run([
            sys.executable, str(MODULE_PATH),
            "--address", "192.0.2.1",
            "--output", str(report),
        ], env=env, text=True, capture_output=True, timeout=5)
        assert result.returncode == 2
        assert "USP_SHELLY_EXPECTED_HOST is required" in result.stderr
        assert not report.exists()
    return 1


def main():
    """Run read-only header evidence regression without panel access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load_module()
    cases = (
        check_live_channels(module)
        + check_unavailable(module)
        + check_version_override(module)
        + check_explicit_host_requirement()
    )
    print(f"SHELLY_READBACK_NATIVE=PASS cases={cases} no_panel_access=1")
    logger.info("SHELLY_READBACK_NATIVE=PASS cases={}", cases)


if __name__ == "__main__":
    main()
