#!/usr/bin/env python3
"""Test the LCD offline/online baseline comparator without devices."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase
from unittest.mock import patch

from loguru import logger


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "lcd-flicker-baseline-compare.py"


def load() -> ModuleType:
    """Import comparison utilities without running the CLI."""
    spec = spec_from_file_location("usp_lcd_baseline_compare", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_trace(path: Path, value: int) -> None:
    """Create synthetic, complete and fresh three-sample traces."""
    from datetime import datetime, timedelta, timezone
    mod = load()
    rows = [{"kind": "meta", "version": "0.115.415-dev",
             "read_only": True}]
    start = datetime(2026, 11, 7, 1, tzinfo=timezone.utc)
    for index in range(3):
        values = {name: value for name in mod.REQUIRED}
        values["Uptime"] = 500 + index * 5
        rows.append({
            "kind": "sample",
            "timestamp_utc": (start + timedelta(seconds=5 * index)
                              ).isoformat(),
            "values": values,
            "age_s": {name: 0 for name in values},
        })
    rows.append({"kind": "summary", "samples": 3,
                 "status": "CAPTURED_NOT_FLICKER_ACCEPTANCE"})
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def rejected(call: object) -> None:
    """Demand fail-closed behavior for invalid baselines."""
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Invalid LCD evidence was accepted")


def snapshot_tests(module: ModuleType) -> None:
    """Verify exact digest, duplicate keys, bounds and private publication."""
    check = TestCase()
    reader = module.load_reader()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        trace = root / "capture.jsonl"
        make_trace(trace, 100)
        original = trace.read_bytes()
        parsed, digest = reader.read_trace_snapshot(trace)
        check.assertEqual(digest, sha256(original).hexdigest())
        check.assertEqual(len(parsed[1]), 3)
        with patch.object(reader, "TRACE_LIMIT", len(original) - 1):
            rejected(lambda: reader.read_trace_snapshot(trace))
        link = root / "link"
        link.symlink_to(trace)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        for bad in (link, fifo, root, root / "absent"):
            rejected(lambda: reader.read_trace_snapshot(bad))
        for bad in (original.replace(b'"read_only": true',
                                     b'"read_only": false, "read_only": true'),
                    original.replace(b'"samples": 3', b'"samples": 3.0'),
                    original.replace(b'"samples": 3', b'"samples": 1e999')):
            trace.write_bytes(bad)
            rejected(lambda: reader.read_trace_snapshot(trace))
        trace.write_bytes(original)
        twin = root / "twin.jsonl"
        twin.write_bytes(original)
        rejected(lambda: module.analyze(trace, twin))
        report = root / "report.json"
        reader.publish_report(report, {"status": "NO_GO"})
        check.assertEqual(report.stat().st_mode & 0o777, 0o600)
        with check.assertRaises(FileExistsError):
            reader.publish_report(report, {"status": "PASS"})
        check.assertEqual(json.loads(report.read_text()), {"status": "NO_GO"})


def main() -> None:
    """Check healthy comparison, reset, incomplete and stale traces."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    with TemporaryDirectory(prefix="usp-lcd-baselines-") as folder:
        offline = Path(folder) / "offline.jsonl"
        online = Path(folder) / "online.jsonl"
        make_trace(offline, 100)
        make_trace(online, 110)
        report = module.analyze(offline, online)
        assert report["status"] == "BASELINE_COMPARISON_ONLY"
        assert report["metrics"]["Free Heap"][
            "median_online_minus_offline"] == 10
        assert not report["visual_flicker_excluded"]
        assert report["metrics"]["Free Heap"]["offline"][
            "max_adjacent_drop"] == 0
        assert module.metric_profile([
            {"values": {"Free Heap": 20}, "age_s": {"Free Heap": 0}},
            {"values": {"Free Heap": 12}, "age_s": {"Free Heap": 0}},
            {"values": {"Free Heap": 15}, "age_s": {"Free Heap": 0}},
        ], "Free Heap")["max_adjacent_drop"] == 8
        rows = [json.loads(line) for line in online.read_text().splitlines()]
        rows[1]["values"]["Uptime"] = 600
        online.write_text("".join(json.dumps(r) + "\n" for r in rows))
        rejected(lambda: module.analyze(offline, online))
        make_trace(online, 110)
        rows = [json.loads(line) for line in online.read_text().splitlines()]
        rows[2]["age_s"]["Free Heap"] = 90
        online.write_text("".join(json.dumps(r) + "\n" for r in rows))
        rejected(lambda: module.analyze(offline, online))
        make_trace(online, 110)
        rows = online.read_text().splitlines()
        online.write_text("\n".join(rows[:-1]) + "\n")
        rejected(lambda: module.analyze(offline, online))
    snapshot_tests(module)
    logger.info("LCD_BASELINE_COMPARE_NATIVE=PASS snapshot_and_bounds no_device")


if __name__ == "__main__":
    main()
