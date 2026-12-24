#!/usr/bin/env python3
"""Guard LCD QA counter reports against stale, lost and reset samples."""

import argparse
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
NAME = "QA LCD Handlers"


def analyzer():
    """Load the read-only trace analyzer without running its CLI."""
    source = ROOT / "tests/lcd-flicker-trace-analyze.py"
    spec = importlib.util.spec_from_file_location("lcd_counter", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def records(values, ages=None, uptimes=None):
    """Build two explicit sample rows with no external data."""
    ages = ages or [1, 1]
    uptimes = uptimes or [100, 105]
    return [
        {"values": {"Uptime": uptime, NAME: value},
         "age_s": {NAME: age}}
        for value, age, uptime in zip(values, ages, uptimes)
    ]


def inspect(module, samples):
    """Summarize samples using production code and verified uptime."""
    uptimes = [s["values"]["Uptime"] for s in samples]
    resets = sum(b < a for a, b in zip(uptimes, uptimes[1:]))
    metrics = module.describe_metrics(samples)
    return module.qa_refresh_diagnostics(metrics, samples, resets)


def test_counter_guards(module):
    """Verify fail-closed behavior across known telemetry hazards."""
    healthy = inspect(module, records([100, 110]))
    assert healthy["sampled_delta"][NAME] == 10
    assert healthy["counter_quality_issues"] == {}
    cases = (
        (records([100, 5]), "COUNTER_DECREASE_OR_RESET"),
        (records([100, 110], ages=[1, 35]), "STALE_CACHE_VALUE"),
        (records([16777216, 16777218]), "FLOAT32_PRECISION_LIMIT"),
        (records([100, 110], uptimes=[110, 2]), "DEVICE_UPTIME_RESET"),
    )
    for samples, reason in cases:
        outcome = inspect(module, samples)
        assert NAME not in outcome["sampled_delta"]
        assert reason in outcome["counter_quality_issues"][NAME]


def test_incomplete_samples(module):
    """Never report a delta from holes or unknown cache timestamps."""
    samples = records([100, 110])
    samples[1]["values"].pop(NAME)
    assert "PARTIAL_COVERAGE" in inspect(
        module, samples)["counter_quality_issues"][NAME]
    samples = records([100, 110])
    samples[1]["age_s"].pop(NAME)
    result = inspect(module, samples)
    assert "CACHE_AGE_UNKNOWN" in result["counter_quality_issues"][NAME]
    assert NAME not in result["sampled_delta"]
    assert "INSUFFICIENT_SAMPLES" in module.qa_counter_issues(
        samples[:1], NAME)


def test_full_trace(module):
    """Prove the real JSONL analyzer marks a reset and keeps baseline."""
    with TemporaryDirectory(prefix="usp-lcd-counter-") as folder:
        trace = Path(folder) / "trace.jsonl"
        samples = records([100, 7])
        rows = [{"kind": "meta", "read_only": True}]
        for index, sample in enumerate(samples):
            rows.append({"kind": "sample",
                         "timestamp_utc": f"2026-11-07T11:00:0{index}Z",
                         **sample})
        rows.append({"kind": "summary", "samples": 2})
        trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
        args = SimpleNamespace(input=trace, event_utc=None, window=30)
        result = module.analyze(args)
        assert result["status"] == "BASELINE_ONLY"
        qa = result["qa_refresh_diagnostics"]
        assert "COUNTER_DECREASE_OR_RESET" in (
            qa["counter_quality_issues"][NAME])
        assert NAME not in qa["sampled_delta"]
        assert not result["flicker_detected_by_software"]


def main():
    """Run synthetic quality checks without contacting devices."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = analyzer()
    test_counter_guards(module)
    test_incomplete_samples(module)
    test_full_trace(module)
    logger.info("LCD_QA_COUNTER_QUALITY_NATIVE=PASS hazards=7 no_device")


if __name__ == "__main__":
    main()
