#!/usr/bin/env python3
"""Verify the QA wrapper cannot compile when any precondition fails."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sys
import time

from loguru import logger


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/lcd-health-qa-build.py"


def fake_voltage_report(path, overrides=None):
    """Write a synthetic voltage report without network requests."""
    finished = round(time.monotonic() - 0.2, 3)
    started = round(finished - 55.0, 3)
    report = {
        "collection_started_monotonic_s": started,
        "collection_finished_monotonic_s": finished,
        "collection_elapsed_s": 55.0,
        "status": "GO_NORMAL_VOLTAGE_OBSERVED",
        "voltages": [225.0] * 12,
        "normal_range_exclusive_v": [207.0, 253.0],
        "max_allowed_window_spread_v": 5.0,
        "requested_samples": 12,
        "sample_interval_seconds": 5,
        "nominal_observation_span_seconds": 55,
        "observed_window_spread_v": 0.0,
        "advisory_only": True,
        "mains_supply_to_server_verified": False,
        "device_settings_changed": False,
        "build_triggered": False,
    }
    report.update(overrides or {})
    path.write_text(json.dumps(report))


def load():
    """Load the wrapper but never call its CLI or external commands."""
    spec = spec_from_file_location("usp_safe_builder", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def simulate(module, build, broken):
    """Use a fake runner to assert an exact fail-closed call order."""
    calls = []

    def runner(label, command, timeout):
        """Record approved step names; fail only the requested step."""
        calls.append(label)
        assert command and timeout >= 1
        if label == "VOLTAGE" and broken != label:
            fake_voltage_report(Path(command[-1]))
        return 2 if label == broken else 0

    with TemporaryDirectory(prefix="usp-qa-build-test-") as folder:
        verdict = module.pipeline(build, Path(folder) / "gate.json",
                                  runner)
    return verdict, calls


def validate_persistent_no_go(module):
    """Save a voltage NO_GO report and refuse accidental overwrite."""
    with TemporaryDirectory(prefix="usp-qa-evidence-") as folder:
        target = Path(folder) / "voltage.json"
        def failed_voltage(build, output, runner):
            """Simulate offline RPC and persist an immutable report."""
            assert not build and output == target
            output.write_text('{"status":"NO_GO_RPC_UNAVAILABLE"}\n')
            return "NO_GO_VOLTAGE"
        args = ["lcd-health-qa-build.py",
                "--voltage-output", str(target)]
        with patch.object(sys, "argv", args), patch.object(
                module, "pipeline", side_effect=failed_voltage):
            try:
                module.main()
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError("Unsafe voltage was accepted")
        assert json.loads(target.read_text())["status"] == (
            "NO_GO_RPC_UNAVAILABLE")
        with patch.object(sys, "argv", args):
            try:
                module.main()
            except SystemExit as error:
                assert error.code == 2
            else:
                raise AssertionError("Existing report was overwritten")


def validate_build_requires_report(module):
    """Reject compilation without explicit retained evidence."""
    args = ["lcd-health-qa-build.py", "--build"]
    with patch.object(sys, "argv", args), patch.object(
            module, "pipeline", side_effect=AssertionError(
                "Pipeline must not start without report path")):
        try:
            module.main()
        except SystemExit as error:
            assert error.code == 2
        else:
            raise AssertionError("No-evidence build was accepted")


def validate_invalid_evidence(module):
    """Never compile after an inconsistent synthetic voltage report."""
    now = time.monotonic()
    variants = (
        ("missing", None),
        ("short_elapsed", {"collection_elapsed_s": 2.0}),
        ("fast_window", {"collection_started_monotonic_s": now - 2.0}),
        ("stale_window", {
            "collection_started_monotonic_s": now - 160.0,
            "collection_finished_monotonic_s": now - 105.0,
        }),
        ("future_finish", {
            "collection_started_monotonic_s": now - 35.0,
            "collection_finished_monotonic_s": now + 20.0,
        }),
        ("boolean_flag", {"advisory_only": 1}),
        ("rejected", {"status": "NO_GO_LOW_VOLTAGE"}),
        ("short", {"voltages": [225.0] * 3}),
        ("unsafe", {"voltages": [225.0] * 11 + [260.0]}),
        ("built", {"build_triggered": True}),
        ("time", {"nominal_observation_span_seconds": 4}),
        ("spread", {"observed_window_spread_v": 10.0}),
    )
    for name, override in variants:
        with TemporaryDirectory(prefix="usp-report-guard-") as folder:
            evidence = Path(folder) / "voltage.json"
            calls = []

            def runner(label, command, timeout):
                """Return success but provide an invalid JSON report."""
                calls.append(label)
                if label == "VOLTAGE" and name != "missing":
                    fake_voltage_report(evidence, override)
                return 0

            verdict = module.pipeline(True, evidence, runner)
            assert verdict == "NO_GO_VOLTAGE_EVIDENCE", name
            assert calls == ["VOLTAGE"], (name, calls)


def main():
    """Test unsafe power, disk, syntax, config and compile paths."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    mod = load()
    for broken in ("VOLTAGE", "DISK", "MAINS_XTENSA", "CONFIG"):
        verdict, calls = simulate(mod, True, broken)
        assert verdict == "NO_GO_" + broken
        assert "COMPILE" not in calls and calls[-1] == broken
    verdict, calls = simulate(mod, False, None)
    assert verdict == "GO_PREFLIGHT_ONLY"
    assert "COMPILE" not in calls
    verdict, calls = simulate(mod, True, "COMPILE")
    assert verdict == "FAIL_COMPILE" and calls[-1] == "COMPILE"
    verdict, calls = simulate(mod, True, "GENERATED_IMAGE")
    assert verdict == "NO_GO_GENERATED_IMAGE"
    verdict, calls = simulate(mod, True, None)
    assert verdict == "QA_IMAGE_BUILT_NOT_AUTHORIZED_TO_FLASH"
    assert calls[-2:] == ["COMPILE", "GENERATED_IMAGE"]
    validate_persistent_no_go(mod)
    validate_build_requires_report(mod)
    validate_invalid_evidence(mod)
    logger.info("LCD_QA_BUILD_WRAPPER_NATIVE=PASS cases=23 no_hardware")


if __name__ == "__main__":
    main()
