#!/usr/bin/env python3
"""Synthetic quality and fail-closed checks for saved LCD trace comparison."""

import argparse
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


SOURCE = Path(__file__).with_name("lcd-session-compare.py")
VERSION = "0.115.422-dev"


def load():
    """Import the comparator without running its CLI."""
    spec = spec_from_file_location("usp_session_compare_native", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capture(start, initial_uptime, count=3):
    """Make a complete synthetic saved trace with fresh core metrics."""
    root = load()
    rows = [{"kind": "meta", "version": VERSION, "read_only": True}]
    for index in range(count):
        values = {name: 100.0 for name in root.METRICS}
        values["Uptime"] = initial_uptime + index * 10
        values["Free Heap"] = 32000 - index * 100
        values["Free PSRAM"] = 3456000 - index * 200
        rows.append({
            "kind": "sample",
            "timestamp_utc": (start + timedelta(seconds=index * 10)
                              ).isoformat(),
            "values": values,
            "age_s": {name: 2.0 for name in values},
        })
    rows.append({"kind": "summary", "samples": count,
                 "status": "CAPTURED_NOT_FLICKER_ACCEPTANCE"})
    return rows


def write(path, rows):
    """Store a synthetic local capture without contacting devices."""
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def must_reject(action, name):
    """Accept only a deterministic validation failure."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Invalid trace accepted: " + name)


def base_cases(work, module):
    """Prove a valid pair and deliberate nonvisual output labels."""
    start = datetime(2026, 11, 9, 18, tzinfo=timezone.utc)
    first = work / "first.jsonl"
    second = work / "second.jsonl"
    initial = capture(start, 1000)
    following = capture(start + timedelta(seconds=40), 1040)
    write(first, initial)
    write(second, following)
    result = module.analyze(first, second, VERSION)
    assert result["status"] == "COMPARABLE_SAVED_TRACES_ONLY"
    assert result["first_samples"] == result["second_samples"] == 3
    assert result["between_captures_gap_s"] == 20
    assert result["uptime_continuity_consistent"] is True
    assert result["metrics"]["Free Heap"]["first"]["median"] == 31900
    assert result["visual_flicker_excluded"] is False
    assert result["memory_leak_excluded"] is False
    assert result["device_contacted"] is False
    return start, first, second, initial, following


def mutation_cases(work, module, first, second, following):
    """Exercise incomplete, reset, stale and inconsistent second traces."""
    cases = (
        ("wrong-version", lambda r: r[0].update(version="0.115.415-dev")),
        ("missing-footer", lambda r: r.pop()),
        ("bad-footer", lambda r: r[-1].update(samples=99)),
        ("duplicate-time", lambda r: r[2].update(
            timestamp_utc=r[1]["timestamp_utc"])),
        ("uptime-reset-inside", lambda r: r[2]["values"].update(Uptime=10)),
        ("uptime-reset-across", lambda r: r[1]["values"].update(Uptime=40)),
        ("uptime-clock-drift", lambda r: r[1]["values"].update(Uptime=2000)),
        ("stale-heap", lambda r: r[2]["age_s"].update({"Free Heap": 90})),
        ("missing-heap", lambda r: r[1]["values"].pop("Free Heap")),
        ("negative-age", lambda r: r[2]["age_s"].update({"Uptime": -2})),
        ("nonfinite", lambda r: r[1]["values"].update(
            {"Free Heap": float("nan")})),
        ("two-samples", lambda r: (
            r.pop(-2), r[-1].update(samples=2))),
        ("readwrite", lambda r: r[0].update(read_only=False)),
    )
    passed = 0
    for name, modify in cases:
        changed = json.loads(json.dumps(following))
        modify(changed)
        write(second, changed)
        passed += must_reject(
            lambda: module.analyze(first, second, VERSION), name)
    write(second, following)
    return passed


def order_cases(work, module, start, first, second, following):
    """Reject overlapping sessions, time gaps and version spoofing."""
    cases = (
        ("overlapping-sessions", start + timedelta(seconds=10), 1010),
        ("reversed-sessions", start - timedelta(seconds=10), 990),
        ("long-gap-drift", start + timedelta(hours=4), 1040),
    )
    passed = 0
    for name, time, uptime in cases:
        write(second, capture(time, uptime))
        passed += must_reject(
            lambda: module.analyze(first, second, VERSION), name)
    write(second, following)
    passed += must_reject(
        lambda: module.analyze(first, second, "0.115.415-dev"),
        "wrong-expected-version")
    return passed


def input_cases(work, module, first, second):
    """Reject short inputs, linked files and excessive capture size."""
    passed = 0
    link = work / "linked.jsonl"
    link.symlink_to(second)
    passed += must_reject(
        lambda: module.analyze(first, link, VERSION), "symlink-input")
    huge = work / "huge.jsonl"
    huge.write_bytes(b" " * (module.MAX_TRACE_BYTES + 1))
    passed += must_reject(
        lambda: module.analyze(first, huge, VERSION), "oversize")
    passed += must_reject(
        lambda: module.analyze(first, first, VERSION), "same-trace-order")
    return passed


def malformed_json_cases(work, module, first, second):
    """Reject nonstandard values and duplicate keys in ignored fields."""
    lines = first.read_text().splitlines()
    base = lines[0]
    cases = (
        ("unused-nan", ',"unused":NaN}'),
        ("unused-infinity", ',"unused":Infinity}'),
        ("unused-neg-infinity", ',"unused":-Infinity}'),
        ("unused-overflow", ',"unused":1e999}'),
        ("duplicate-version", ',"version":"0.115.422-dev"}'),
        ("nested-duplicate", ',"extra":{"key":1,"key":2}}'),
        ("too-deep", ',"extra":' + "[" * 1100 + "0" +
         "]" * 1100 + "}"),
    )
    count = 0
    for name, insertion in cases:
        bad = work / (name + ".jsonl")
        altered = list(lines)
        altered[0] = base[:-1] + insertion
        bad.write_text("\n".join(altered) + "\n")
        count += must_reject(
            lambda: module.analyze(bad, second, VERSION), name)
    return count


def special_path_cases(work, module, first, second):
    """Reject linked ancestor, special file and path traversal inputs."""
    directory = work / "linked-parent"
    directory.symlink_to(first.parent, target_is_directory=True)
    cases = (("linked-parent", directory / first.name),
             ("folder-input", first.parent))
    fifo = work / "named-pipe"
    os.mkfifo(fifo)
    cases += (("fifo-input", fifo),)
    sub = work / "sub"
    sub.mkdir()
    cases += (("parent-traversal", sub / ".." / first.name),)
    return sum(must_reject(
        lambda path=path: module.analyze(path, second, VERSION), name)
        for name, path in cases)


def encoded_input_case(work, module, second):
    """Reject byte sequences that cannot be decoded as JSONL UTF-8."""
    bad = work / "invalid-utf8.jsonl"
    bad.write_bytes(b"\xff\xfe" + b" " * 50)
    return must_reject(
        lambda: module.analyze(bad, second, VERSION), "bad-utf8")


def hash_binding_case(module, first, second):
    """Bind the reported hashes to exactly the validated input bytes."""
    report = module.analyze(first, second, VERSION)
    assert report["sha256"]["first"] == hashlib.sha256(
        first.read_bytes()).hexdigest()
    assert report["sha256"]["second"] == hashlib.sha256(
        second.read_bytes()).hexdigest()
    assert report["device_contacted"] is False
    return 1


def quoted_depth_case(work, module, first, second):
    """Accept literal brackets in quoted metadata, not as JSON nesting."""
    rows = first.read_text().splitlines()
    marker = json.loads(rows[0])
    marker["unused"] = "[" * 150 + ' escaped " brace {} ' + "]" * 150
    rows[0] = json.dumps(marker)
    file = work / "quoted-brackets.jsonl"
    file.write_text("\n".join(rows) + "\n")
    result = module.analyze(file, second, VERSION)
    assert result["status"] == "COMPARABLE_SAVED_TRACES_ONLY"
    assert result["sha256"]["first"] == hashlib.sha256(
        file.read_bytes()).hexdigest()
    return 1


def pinned_snapshot_case(work, module, first, second):
    """Verify replacement after snapshot cannot change validated evidence."""
    original = first.read_bytes()
    verifier = module.verify_capture
    changed = [False]

    def replace_source(*args):
        if not changed[0]:
            first.write_bytes(b"changed-after-snapshot")
            changed[0] = True
        return verifier(*args)
    module.verify_capture = replace_source
    try:
        report = module.analyze(first, second, VERSION)
    finally:
        module.verify_capture = verifier
        first.write_bytes(original)
    assert changed[0]
    assert report["sha256"]["first"] == hashlib.sha256(
        original).hexdigest()
    assert report["device_contacted"] is False
    return 1


def cli_publication_case(work: Path, first: Path, second: Path) -> int:
    """Verify a real offline CLI report and refusal to overwrite it."""
    output = work / "session-report.json"
    command = [sys.executable, str(SOURCE), "--first", str(first),
               "--second", str(second), "--expected-version", VERSION,
               "--output", str(output)]
    result = subprocess.run(command, capture_output=True, timeout=20)
    if result.returncode != 0:
        raise AssertionError("Session CLI failed to publish")
    raw = output.read_bytes()
    report = json.loads(raw)
    if (report != load().analyze(first, second, VERSION)
            or output.stat().st_mode & 0o777 != 0o600):
        raise AssertionError("Session CLI report contract mismatch")
    repeated = subprocess.run(command, capture_output=True, timeout=20)
    if repeated.returncode == 0 or output.read_bytes() != raw:
        raise AssertionError("Existing session report was not protected")
    return 2


def invalid_report_case(work: Path) -> int:
    """Reject non-finite data before creating a report file."""
    reader = load().module_from_file("trace_report_test",
                                    "lcd-flicker-trace-analyze.py")
    output = work / "invalid-report.json"
    try:
        reader.publish_report(output, {"metric": float("nan")})
    except ValueError:
        if output.exists():
            raise AssertionError("Invalid report left a file")
        return 1
    raise AssertionError("Nonfinite report accepted")


def main():
    """Complete all offline test cases with an explicit PASS count."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    with TemporaryDirectory(prefix="usp-lcd-session-qa-") as folder:
        work = Path(folder)
        start, first, second, original, following = base_cases(work, module)
        count = 1
        count += mutation_cases(work, module, first, second, following)
        count += order_cases(work, module, start, first, second, following)
        count += input_cases(work, module, first, second)
        count += malformed_json_cases(work, module, first, second)
        count += special_path_cases(work, module, first, second)
        count += encoded_input_case(work, module, second)
        count += hash_binding_case(module, first, second)
        count += quoted_depth_case(work, module, first, second)
        count += pinned_snapshot_case(work, module, first, second)
        count += cli_publication_case(work, first, second)
        count += invalid_report_case(work)
    logger.info("LCD_SESSION_COMPARISON_NATIVE=PASS cases={} no_device=1",
                count)


if __name__ == "__main__":
    main()
