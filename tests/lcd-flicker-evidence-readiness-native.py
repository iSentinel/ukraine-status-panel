#!/usr/bin/env python3
"""Test fail-closed LCD visual evidence checks using synthetic fixtures."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
RAW_SAMPLE = b'{"synthetic_for_host_test": true}\n'
RAW_DIGEST = sha256(RAW_SAMPLE).hexdigest()
VERSION = "0.115.441-dev"


def load_readiness() -> ModuleType:
    """Import the real read-only checker, not any firmware component."""
    target = ROOT / "scripts/lcd-flicker-evidence-readiness.py"
    spec = spec_from_file_location("lcd_flicker_readiness", target)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic() -> list[dict]:
    """Create explicitly fictional evidence for one aligned capture."""
    window = {
        "id": "synthetic-host-window",
        "started_utc": "2026-11-07T19:55:00+00:00",
        "ended_utc": "2026-11-07T20:05:00+00:00",
    }
    baseline = {
        "sample_count": 120, "capture_seconds": 600,
        "max_gap_s": 5.1, "lcd_frame_completion_counters_installed": True,
        "physical_lcd_visual_flicker_accepted": True,
        "physical_panel_version": VERSION, "trace_sha256": RAW_DIGEST,
    }
    analysis = {"capture_completed": True, "version": VERSION,
                "raw_sha256": RAW_DIGEST}
    uart = {
        "profiles": 10, "profiles_without_ready": 0,
        "profiles_ready_unknown": 0, "firmware_version": VERSION,
    }
    frame = {
        "source": "device_readonly", "hardware_confirmed": 100,
        "timestamp_alignment_verified": True, "unconfirmed_frames": 0,
        "dropped_events": 0, "firmware_version": VERSION,
    }
    human = {
        "source": "human_manual", "visual_no_flicker_accepted": True,
        "timestamp_utc": "2026-11-07T20:00:00+00:00",
        "observed_firmware_version": VERSION,
        "capture_session": {"id": window["id"]},
    }
    for record in (baseline, analysis, uart, frame):
        record["capture_session"] = window.copy()
    return [baseline, analysis, uart, frame, human]


def negative_cases(model: ModuleType) -> int:
    """Reject incomplete, ambiguous and false-positive evidence."""
    changes = (
        (0, "sample_count", 13), (0, "capture_seconds", 60),
        (0, "sample_count", float("inf")),
        (0, "capture_seconds", float("nan")),
        (0, "max_gap_s", float("nan")),
        (0, "max_gap_s", None),
        (0, "lcd_frame_completion_counters_installed", False),
        (0, "physical_lcd_visual_flicker_accepted", False),
        (1, "capture_completed", False),
        (2, "profiles_without_ready", 3), (2, "profiles", 0),
        (2, "profiles_without_ready", False),
        (2, "profiles_ready_unknown", None),
        (3, "hardware_confirmed", 0),
        (3, "unconfirmed_frames", 1), (3, "dropped_events", 1),
        (4, "timestamp_utc", "2026-11-07T20:00:00"),
        (4, "visual_no_flicker_accepted", False),
        (3, "firmware_version", "0.115.459-dev"),
        (4, "timestamp_utc", "2026-11-07T20:06:00+00:00"),
        (1, "raw_sha256", "0" * 64),
    )
    for index, field, value in changes:
        records = deepcopy(synthetic())
        records[index][field] = value
        report = model.assess(*records, telemetry_sha256=RAW_DIGEST)
        assert report["status"] == "NO_GO", field
    assert model.assess(*synthetic()[:3])["status"] == "NO_GO"
    return len(changes) + 1


def window_cases(model: ModuleType) -> int:
    """Reject timestamps outside a common session on the same firmware."""
    scenarios = (
        (2, "id", "different", "capture_session_id_unverified"),
        (3, "started_utc", "not UTC", "capture_session_window_missing"),
        (3, "ended_utc", "2026-11-07T20:07:00+02:00",
         "capture_session_window_missing"),
        (2, "ended_utc", "2026-11-07T19:57:00+00:00",
         "visual_observation_outside_capture"),
        (1, "ended_utc", "2026-11-07T20:06:00+00:00",
         "capture_session_analysis_window_mismatch"),
        (3, "started_utc", "2026-11-07T20:06:00+00:00",
         "capture_session_window_missing"),
    )
    for slot, key, value, expected in scenarios:
        records = synthetic()
        records[slot]["capture_session"][key] = value
        report = model.assess(*records, telemetry_sha256=RAW_DIGEST)
        missing = report["missing"]
        assert expected in missing, (key, missing)
    disjoint = synthetic()
    disjoint[2]["capture_session"].update(
        started_utc="2026-11-07T20:06:00+00:00",
        ended_utc="2026-11-07T20:07:00+00:00",
    )
    missing = model.assess(*disjoint, telemetry_sha256=RAW_DIGEST)["missing"]
    assert "capture_session_windows_do_not_overlap" in missing
    missing = model.assess(*synthetic())["missing"]
    assert "capture_session_telemetry_sha256_mismatch" in missing
    return len(scenarios) + 2


def cli_session(model: ModuleType) -> int:
    """Hash the raw file through the normal CLI, including a damaged copy."""
    names = ("baseline", "analysis", "uart", "frame", "human")
    with TemporaryDirectory(prefix="usp-lcd-session-cli-") as folder:
        root = Path(folder)
        args = [sys.executable, str(Path(model.__file__))]
        for name, record in zip(names, synthetic()):
            path = root / f"{name}.json"
            path.write_text(json.dumps(record))
            args.extend((f"--{name}", str(path)))
        raw = root / "capture.jsonl"
        raw.write_bytes(RAW_SAMPLE)
        args.extend(("--raw-telemetry", str(raw)))
        for status in ("EVIDENCE_READY_MANUAL_REVIEW", "NO_GO"):
            report = root / f"{status}.json"
            subprocess.run([*args, "--output", str(report)], check=True,
                           capture_output=True, timeout=20)
            saved = json.loads(report.read_text())
            assert saved["status"] == status
            assert saved["may_accept_firmware"] is False
            raw.write_bytes(b"changed bytes")
    return 1


def existing_baseline_is_not_release_ready(model: ModuleType) -> None:
    """Check real historical evidence without contacting the panel."""
    recorded = [model.safe_object(model.DEFAULTS[name])
                for name in ("baseline", "analysis", "uart")]
    result = model.assess(*recorded)
    assert result["status"] == "NO_GO"
    assert "per_frame_completion_counters_missing" in result["missing"]
    assert "physical_visual_acceptance_missing" in result["missing"]


def nonfinite_file_rejected(model: ModuleType) -> None:
    """Require strict JSON decoding even for manually supplied evidence."""
    with TemporaryDirectory(prefix="usp-lcd-evidence-negative-") as folder:
        path = Path(folder) / "invalid.json"
        for invalid in ('{"capture_seconds":NaN}', '{"count":1,"count":2}'):
            path.write_text(invalid)
            try:
                model.safe_object(path)
            except ValueError:
                continue
            raise AssertionError("Ambiguous JSON evidence was accepted")


def bounded_file_cases(model: ModuleType) -> int:
    """Reject unsafe inputs, oversized raw telemetry and mutation."""
    check = TestCase()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        item = root / "input"
        item.write_bytes(b"{}")
        check.assertEqual(model.safe_object(item), {})
        link = root / "link"
        link.symlink_to(item)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        for bad in (link, fifo, root, root / "missing"):
            with check.assertRaises(ValueError):
                model.safe_object(bad)
            with check.assertRaises(ValueError):
                model.raw_telemetry_digest(bad)
        for raw in (b"", b'{"a":1e999}', b" " * (model.JSON_LIMIT + 1)):
            item.write_bytes(raw)
            with check.assertRaises(ValueError):
                model.safe_object(item)
        item.write_bytes(b"12345")
        with patch.object(model, "RAW_LIMIT", 4):
            with check.assertRaises(ValueError):
                model.raw_telemetry_digest(item)
        check.assertEqual(model.raw_telemetry_digest(item),
                          sha256(b"12345").hexdigest())
        before = item.stat()
        item.write_bytes(b"67890")
        with check.assertRaises(ValueError):
            model.check_snapshot(before, item.stat(), 5, 10)
    return 15


def strict_numeric_cases(model: ModuleType) -> int:
    """Reject fractional counts, malformed objects and nonfinite numbers."""
    check = TestCase()
    for value in (120.5, 120.0, True, float("inf"), float("nan")):
        records = synthetic()
        records[0]["sample_count"] = value
        check.assertEqual(model.assess(*records, telemetry_sha256=RAW_DIGEST)
                          ["status"], "NO_GO")
    records = synthetic()
    records[0] = []
    check.assertEqual(model.assess(*records)["status"], "NO_GO")
    check.assertFalse(model.at_most({"n": 10**1000}, "n", 8))
    return 7


def private_report_cases(model: ModuleType) -> int:
    """Require exclusive publication and private report permissions."""
    check = TestCase()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "report.json"
        model.publish_report(path, {"status": "NO_GO"})
        check.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with check.assertRaises(FileExistsError):
            model.publish_report(path, {"status": "PASS"})
        check.assertEqual(json.loads(path.read_text()), {"status": "NO_GO"})
    return 3


def main() -> None:
    """Exercise the evidence gate, never sign off on a real display."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model = load_readiness()
    complete = model.assess(*synthetic(), telemetry_sha256=RAW_DIGEST)
    assert complete["status"] == "EVIDENCE_READY_MANUAL_REVIEW"
    assert not complete["may_accept_firmware"]
    assert not complete["physical_flicker_fixed"]
    rejected = negative_cases(model) + window_cases(model) + cli_session(model)
    existing_baseline_is_not_release_ready(model)
    nonfinite_file_rejected(model)
    rejected += 2
    extra = (bounded_file_cases(model) + strict_numeric_cases(model)
             + private_report_cases(model))
    logger.info("LCD_FLICKER_BOUNDED_CHECKS=PASS checks={}", extra)
    logger.info(
        "LCD_FLICKER_EVIDENCE_NATIVE=PASS synthetic_positive=1 "
        "synthetic_negative={} historical_status=NO_GO", rejected)


if __name__ == "__main__":
    main()
