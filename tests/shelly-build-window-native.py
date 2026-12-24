#!/usr/bin/env python3
"""Verify the long Shelly pre-build window using fake RPC and fake clock."""

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/shelly-build-voltage-preflight.py"


def load_gate():
    """Load the actual preflight without invoking its CLI."""
    spec = importlib.util.spec_from_file_location("usp_voltage_window", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scenario(gate, values):
    """Collect every synthetic value without sleeping or opening RPC."""
    received, sleeps = [], []
    def fake_read(opener):
        """Consume only the supplied synthetic voltage sequence."""
        value = values[len(received)]
        received.append(value)
        return value

    with patch.object(gate, "build_opener", return_value=object()), \
         patch.object(gate, "read_voltage", side_effect=fake_read), \
         patch.object(gate.time, "sleep", side_effect=sleeps.append):
        readings = gate.collect(gate.DEFAULT_SAMPLES,
                                gate.DEFAULT_INTERVAL_SECONDS)
    assert readings == values
    assert len(received) == gate.DEFAULT_SAMPLES
    assert len(sleeps) == gate.DEFAULT_SAMPLES - 1
    assert sum(sleeps) == 55
    return gate.classify(readings)


def verify_cli_clock(gate, broken):
    """Run the real CLI under a fake clock, without any device access."""
    elapsed = [0.0]

    def fake_sleep(seconds):
        """Advance the synthetic monotonic clock instead of sleeping."""
        elapsed[0] += seconds

    def fake_monotonic():
        """Provide a stable synthetic clock across the 12 readings."""
        return 100000.0 + elapsed[0]

    with TemporaryDirectory(prefix="usp-voltage-clock-") as folder:
        output = Path(folder) / "measured.json"
        argv = ["voltage-preflight", "--output", str(output)]
        readings = ValueError("synthetic RPC failure") if broken else (
            [225.0] * 12)
        with patch.object(sys, "argv", argv), patch.object(
            gate, "build_opener", return_value=object()
        ), patch.object(
            gate, "read_voltage", side_effect=readings
        ), patch.object(
            gate.time, "sleep", side_effect=fake_sleep
        ), patch.object(
            gate.time, "monotonic", side_effect=fake_monotonic
        ):
            try:
                gate.main()
            except SystemExit as result:
                assert result.code == (2 if broken else 0)
            else:
                raise AssertionError("CLI did not exit")
        report = json.loads(output.read_text())
    verify_cli_report(report, broken)


def verify_cli_report(report, broken):
    """Check a synthetic success/failure CLI report exactly."""
    if broken:
        assert report["status"] == "NO_GO_RPC_UNAVAILABLE"
        assert report["collection_elapsed_s"] == 0.0
        assert not report["voltages"]
    else:
        assert report["status"] == "GO_NORMAL_VOLTAGE_OBSERVED"
        assert report["collection_elapsed_s"] == 55.0
        assert report["collection_finished_monotonic_s"] == 100055.0
        assert len(report["voltages"]) == 12
    assert report["build_triggered"] is False


def main():
    """Check stable, drifting and critical 55-second sample windows."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    gate = load_gate()
    assert gate.DEFAULT_SAMPLES == 12
    assert gate.DEFAULT_INTERVAL_SECONDS == 5
    assert scenario(gate, [225.0] * 12) == (
        "GO_NORMAL_VOLTAGE_OBSERVED")
    drift = [225.0] * 6 + [231.0] * 6
    assert scenario(gate, drift) == "NO_GO_VOLATILE_NORMAL_VOLTAGE"
    critical = [225.0] * 11 + [189.0]
    assert scenario(gate, critical) == "NO_GO_CRITICAL_LOW_VOLTAGE"
    high = [225.0] * 11 + [255.0]
    assert scenario(gate, high) == "NO_GO_CRITICAL_HIGH_VOLTAGE"
    verify_cli_clock(gate, broken=False)
    verify_cli_clock(gate, broken=True)
    logger.info("SHELLY_BUILD_WINDOW_NATIVE=PASS scenarios=6 "
                "samples=12 span=55s no_network")


if __name__ == "__main__":
    main()
