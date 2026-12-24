#!/usr/bin/env python3
"""Offline tests for safe LCD telemetry correlation reports."""

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from loguru import logger


def load_analyzer():
    """Load the analyzer without triggering command-line handling."""
    path = Path(__file__).with_name("lcd-flicker-trace-analyze.py")
    spec = importlib.util.spec_from_file_location("lcd_trace", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_trace(path, complete=True, readonly=True):
    """Create synthetic events without connecting to real hardware."""
    rows = [
        {"kind": "meta", "read_only": readonly, "version": "0.115.415-dev"},
        {"kind": "sample", "timestamp_utc": "2026-11-06T14:00:00+00:00",
         "values": {"Free Heap": 35000, "Uptime": 40}, "age_s": {}},
        {"kind": "sample", "timestamp_utc": "2026-11-06T14:00:05+00:00",
         "values": {"Free Heap": 34000, "Uptime": 45}, "age_s": {}},
    ]
    if complete:
        rows.append({"kind": "summary", "samples": 2})
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_reports(module):
    """Check baseline, incident alignment and unfinished capture."""
    with TemporaryDirectory() as temporary:
        trace = Path(temporary) / "trace.jsonl"
        make_trace(trace)
        args = SimpleNamespace(input=trace, event_utc=None, window=5)
        baseline = module.analyze(args)
        assert baseline["status"] == "BASELINE_ONLY"
        assert baseline["capture_completed"] is True
        assert baseline["metrics"]["Free Heap"]["min"] == 34000
        args.event_utc = "2026-11-06T14:00:03Z"
        event = module.analyze(args)
        assert len(event["nearby_samples"]) == 2
        args.event_utc = "2026-11-06T14:00:02Z"
        args.window = 1
        assert module.analyze(args)["status"] == "EVENT_UNSAMPLED_GAP"
        args.event_utc = "2026-11-06T15:00:00+00:00"
        assert module.analyze(args)["status"] == "EVENT_OUTSIDE_CAPTURE"
        assert "age_s" in event["nearby_samples"][0]
        assert not event["stale_metric_sample_counts"]
        assert module.stale_metric_counts([
            {"age_s": {"Wi-Fi RSSI": 45, "Free Heap": 2}},
            {"age_s": {"Wi-Fi RSSI": 31}},
        ]) == {"Wi-Fi RSSI": 2}
        make_trace(trace, complete=False)
        assert module.analyze(args)["status"] == "INCOMPLETE_CAPTURE"
        rows = [json.loads(line) for line in trace.read_text().splitlines()]
        rows.append({"kind": "interruption", "reason": "NATIVE_API_DISCONNECTED"})
        trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
        report = module.analyze(args)
        assert report["status"] == "INTERRUPTED_CAPTURE"
        assert report["interruption_reason"] == "NATIVE_API_DISCONNECTED"


def test_qa_refresh_diagnostics(module):
    """Keep optional counter changes distinct from physical flicker."""
    absent = module.qa_refresh_diagnostics({"Uptime": {"min": 10}})
    assert not absent["available"] and not absent["complete"]
    values = {
        "QA LCD Handlers": {"last_minus_first": 100},
        "QA LCD Render Missing Ready": {"last_minus_first": 2},
        "QA LCD Max Handler Duration": {
            "max": 180, "last_minus_first": 10},
    }
    partial = module.qa_refresh_diagnostics(values)
    assert partial["available"] and not partial["complete"]
    assert partial["sampled_delta"]["QA LCD Render Missing Ready"] == 2
    assert "QA LCD Max Handler Duration" not in partial["sampled_delta"]
    assert partial["max_handler_ms"] == 180
    assert partial["not_visual_flicker_evidence"] is True
    full = {name: {"last_minus_first": 4, "max": 12}
            for name in module.QA_REFRESH_FIELDS}
    assert module.qa_refresh_diagnostics(full)["complete"]


def test_rejection(module):
    """Reject timestamps without offsets and untrusted source metadata."""
    with TemporaryDirectory() as temporary:
        trace = Path(temporary) / "trace.jsonl"
        make_trace(trace)
        rows = [json.loads(line) for line in trace.read_text().splitlines()]
        rows[-1]["samples"] = 100
        trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
        try:
            module.read_trace(trace)
        except ValueError:
            pass
        else:
            raise AssertionError("Corrupt footer was accepted")
        make_trace(trace, readonly=False)
        try:
            module.read_trace(trace)
        except ValueError:
            pass
        else:
            raise AssertionError("Non-readonly trace was accepted")
        try:
            module.utc_datetime("2026-11-06T14:00:00")
        except ValueError:
            pass
        else:
            raise AssertionError("Naive timestamp was accepted")


def test_corrupt_jsonl_rejection(module):
    """Reject plausible-looking truncated or forged trace records."""
    with TemporaryDirectory() as directory:
        path = Path(directory) / "trace.jsonl"
        make_trace(path)
        baseline = [json.loads(x) for x in path.read_text().splitlines()]
        cases = []
        cases.append(baseline + [baseline[-1]])
        cases.append(baseline[:1] + [baseline[-1]] + baseline[1:])
        cases.append(baseline[:2] + [baseline[0]] + baseline[2:])
        cases.append(baseline[:-1] + [{"kind": "other"}])
        cases.append(baseline[:-1] + [{"kind": "sample"}])
        for key, value in (("Uptime", float("nan")),
                           ("Uptime", True)):
            rows = json.loads(json.dumps(baseline))
            rows[1]["values"][key] = value
            cases.append(rows)
        for field, value in (("Uptime", -1), ("Free Heap", float("inf"))):
            rows = json.loads(json.dumps(baseline))
            rows[1]["age_s"][field] = value
            cases.append(rows)
        rows = json.loads(json.dumps(baseline))
        rows[2]["timestamp_utc"] = rows[1]["timestamp_utc"]
        cases.append(rows)
        rows = json.loads(json.dumps(baseline))
        rows[-1] = {"kind": "interruption", "samples_saved": 5}
        cases.append(rows)
        for rows in cases:
            path.write_text("".join(json.dumps(x) + "\n" for x in rows))
            try:
                module.read_trace(path)
            except ValueError:
                continue
            raise AssertionError("Invalid telemetry JSONL was accepted")


def test_manual_marker(module):
    """Correlate a real-format human event and reject untrusted markers."""
    with TemporaryDirectory() as temporary:
        trace = Path(temporary) / "trace.jsonl"
        marker = Path(temporary) / "marker.json"
        make_trace(trace)
        marker.write_text(json.dumps({
            "kind": "human_visual_flicker_marker",
            "source": "human_manual", "flicker_observed": True,
            "timestamp_utc": "2026-11-06T14:00:03+00:00",
        }))
        args = SimpleNamespace(input=trace, event_utc=None,
                               event_file=marker, window=5)
        report = module.analyze(args)
        assert report["status"] == "HUMAN_EVENT_CORRELATION"
        marker.write_text(json.dumps({"kind": "automated_flicker_guess"}))
        try:
            module.analyze(args)
        except ValueError:
            pass
        else:
            raise AssertionError("Untrusted visual marker was accepted")


def main():
    """Run offline checks with no device side effects."""
    module = load_analyzer()
    test_reports(module)
    test_qa_refresh_diagnostics(module)
    test_rejection(module)
    test_manual_marker(module)
    test_corrupt_jsonl_rejection(module)
    logger.info("LCD_TRACE_ANALYZER_NATIVE=PASS baseline incident partial safety")


if __name__ == "__main__":
    main()
