#!/usr/bin/env python3
"""Synthetic fail-closed checks for 600-second saved RGB coverage."""

import argparse
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


SOURCE = Path(__file__).with_name("lcd-rgb-sampled-coverage.py")
SENSORS = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
           "LCD Logical Page Index")


def load():
    """Import coverage checker without executing its command-line entry."""
    spec = spec_from_file_location("usp_rgb_coverage_native", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_rows(count=121, interval=5):
    """Produce a valid completed synthetic Native API diagnostic trace."""
    start = datetime(2026, 11, 10, 0, tzinfo=timezone.utc)
    meta = {"kind": "meta", "schema": 1, "source": "native_api_readonly",
            "version": "0.115.422-dev", "native_identity_checked": True,
            "read_only": True}
    rows = [meta]
    for i in range(count):
        stamp = start + timedelta(seconds=i * interval)
        rows.append({
            "kind": "sample", "timestamp_utc": stamp.isoformat(),
            "values": dict(zip(SENSORS, (0, 0, 0))),
            "age_s": dict.fromkeys(SENSORS, 1.0),
        })
    rows.append({"kind": "summary", "samples": count, "read_only": True,
                 "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"})
    return rows


def write(path, rows):
    """Write local synthetic JSONL with no device network interaction."""
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def reject(action, name):
    """Require a parser failure for malformed or untrusted saved input."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Unsafe evidence accepted: " + name)


def positive_cases(checker, path):
    """Distinguish sampled coverage from real physical LCD acceptance."""
    passed = 0
    for count in (121, 122):
        write(path, make_rows(count))
        report = checker.assess(path)
        assert report["status"] == (
            "SAMPLED_COVERAGE_ONLY_NOT_VISUAL_ACCEPTANCE")
        assert report["sampling_gate_pass"]
        assert report["rgb_counters_gate_pass"]
        assert not report["flicker_absence_proven"]
        assert not report["actual_lcd_frame_completion_proven"]
        assert not report["owner_visual_marker_present"]
        assert not report["physical_firmware_accepted"]
        passed += 1
    return passed


def inadequate_coverage(checker, path):
    """Reject short traces and significant timing gaps without acceptance."""
    passed = 0
    for count in (119, 120):
        write(path, make_rows(count))
        report = checker.assess(path)
        assert report["status"].startswith("NO_GO_")
        assert not report["sampling_gate_pass"]
        passed += 1
    rows = make_rows()
    start = datetime.fromisoformat(rows[81]["timestamp_utc"])
    for row in rows[81:-1]:
        stamp = datetime.fromisoformat(row["timestamp_utc"])
        row["timestamp_utc"] = (stamp + timedelta(seconds=9)).isoformat()
    write(path, rows)
    report = checker.assess(path)
    assert report["max_gap_seconds"] == 14
    assert not report["sampling_gate_pass"]
    assert report["span_seconds"] > 600
    return passed + 1


def counter_cases(checker, path):
    """Require review on a restart or backward RGB counter sample."""
    passed = 0
    for kind in ("restart", "counter-decrease"):
        rows = make_rows()
        if kind == "restart":
            for row in rows[51:-1]:
                row["values"][SENSORS[1]] = 1
        else:
            rows[1]["values"][SENSORS[0]] = 5
            rows[2]["values"][SENSORS[0]] = 0
        write(path, rows)
        report = checker.assess(path)
        assert report["status"].startswith("NO_GO_")
        assert not report["rgb_counters_gate_pass"]
        passed += 1
    return passed


def malformed_cases(checker, path):
    """Reject incorrect identity, stale readings and broken final footer."""
    cases = ("wrong-version", "no-identity", "no-footer",
             "wrong-footer-count", "stale", "reverse-time")
    passed = 0
    for name in cases:
        rows = make_rows()
        if name == "wrong-version":
            rows[0]["version"] = "0.115.415-dev"
        elif name == "no-identity":
            rows[0]["native_identity_checked"] = False
        elif name == "no-footer":
            rows.pop()
        elif name == "wrong-footer-count":
            rows[-1]["samples"] = 100
        elif name == "stale":
            rows[75]["age_s"][SENSORS[2]] = 45
        else:
            rows[75]["timestamp_utc"] = rows[74]["timestamp_utc"]
        write(path, rows)
        passed += reject(lambda: checker.assess(path), name)
    return passed


def hostile_json_cases(checker, folder):
    """Reject nonstandard JSON, duplicates, special files and symlinks."""
    path = folder / "malformed.jsonl"
    lines = [json.dumps(row) for row in make_rows()]
    changes = (
        ("nan-hidden", ',"unused":NaN}'),
        ("double-version", ',"version":"0.115.422-dev"}'),
        ("nested", ',"extra":' + "[" * 70 + "0" + "]" * 70 + "}"),
    )
    passed = 0
    for name, fragment in changes:
        changed = list(lines)
        changed[0] = changed[0][:-1] + fragment
        path.write_text("\n".join(changed) + "\n")
        passed += reject(lambda: checker.assess(path), name)
    path.write_bytes(b"\xff" + b" " * 50)
    passed += reject(lambda: checker.assess(path), "invalid-utf8")
    huge = folder / "huge.jsonl"
    huge.write_bytes(b"x" * 524289)
    passed += reject(lambda: checker.assess(huge), "oversize")
    fifo = folder / "fifo"
    os.mkfifo(fifo)
    passed += reject(lambda: checker.assess(fifo), "fifo")
    link = folder / "linked"
    link.symlink_to(path)
    passed += reject(lambda: checker.assess(link), "symlink-file")
    return passed


def main():
    """Run synthetic cases with a clear PASS total and no physical calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    checker = load()
    with TemporaryDirectory(prefix="usp-rgb-coverage-native-") as directory:
        root = Path(directory)
        trace = root / "trace.jsonl"
        total = positive_cases(checker, trace)
        total += inadequate_coverage(checker, trace)
        total += counter_cases(checker, trace)
        total += malformed_cases(checker, trace)
        total += hostile_json_cases(checker, root)
    logger.info("LCD_RGB_SAMPLED_COVERAGE_NATIVE=PASS cases={} "
                "hardware_acceptance=False no_device=1", total)


if __name__ == "__main__":
    main()
