#!/usr/bin/env python3
"""Offline acceptance tests for future owner-supplied A-B-A markers."""

import argparse
from datetime import datetime, timezone, timedelta
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


STAGED = Path(__file__).resolve().parent
NAMES = ("RGB Late Frame Confirmations", "RGB Hard Restart Attempts",
         "LCD Logical Page Index")


def load_model(name, path):
    """Load only an explicit reviewed source file."""
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_inspect(correlation, trace, marker):
    """Pin a known synthetic fixture before calling real correlation."""
    digest = hashlib.sha256(trace.read_bytes()).hexdigest()
    return correlation.inspect(trace, marker, digest)


def fake_trace(path, pages):
    """Create complete synthetic diagnostic evidence, not physical readings."""
    meta = {"kind": "meta", "schema": 1,
            "source": "native_api_readonly", "version": "0.115.422-dev",
            "read_only": True, "native_identity_checked": True}
    base = datetime(2026, 11, 8, 20, 0, tzinfo=timezone.utc)
    rows = [meta]
    for index, page in enumerate(pages):
        values = dict(zip(NAMES, (0, 0, page)))
        rows.append({
            "kind": "sample", "timestamp_utc":
                (base + timedelta(seconds=5 * index)).isoformat(),
            "values": values, "age_s": dict.fromkeys(NAMES, 1),
        })
    rows.append({"kind": "summary", "samples": len(pages), "read_only": True,
                 "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"})
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def marker_cli(folder, at, observed="not_evaluated",
               from_page="Home", to_page="Map"):
    """Use the real standalone CLI to create an explicitly fake test marker."""
    output = folder / "marker.json"
    if output.exists():
        output.unlink()
    command = [sys.executable, str(STAGED / "manual-page-marker.py"),
               "--from-page", from_page, "--to-page", to_page, "--at", at,
               "--observed", observed, "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True,
                            timeout=10)
    if result.returncode:
        raise RuntimeError(result.stderr)
    again = subprocess.run(command, capture_output=True, timeout=10)
    assert again.returncode != 0
    return output


def basic_cases(correlation, folder):
    """Differentiate unobserved, sampled and out-of-window manual changes."""
    trace = folder / "trace.jsonl"
    instant = "2026-11-08T20:00:05Z"
    marker = marker_cli(folder, instant)
    fake_trace(trace, [0, 0, 0, 0])
    result = fixture_inspect(correlation, trace, marker)
    assert result["status"] == "NO_GO_HUMAN_SWITCH_UNOBSERVED_BY_SAMPLED_INDEX"
    assert result["automated_flicker_absence_proven"] is False
    fake_trace(trace, [0, 7, 0, 0])
    result = fixture_inspect(correlation, trace, marker)
    assert result["status"] == (
        "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT")
    marker_cli(folder, "2026-11-08T20:00:10Z")
    fake_trace(trace, [0, 7, 7, 7])
    assert fixture_inspect(correlation, trace, marker)["status"] == (
        "NO_GO_HUMAN_SWITCH_UNOBSERVED_BY_SAMPLED_INDEX")
    marker_cli(folder, "2026-11-08T20:01:30Z")
    assert fixture_inspect(correlation, trace, marker)["status"] == (
        "NO_GO_HUMAN_EVENT_OUTSIDE_RGB_CAPTURE")
    return trace, marker


def invalid_cases(correlation, trace, marker):
    """Reject altered marker source, missing timezone and same page."""
    original = json.loads(marker.read_text())
    variants = (
        {"source": "software"},
        {"timestamp_utc": "2026-11-08T20:00:05"},
        {"from_page": "Map", "to_page": "Map"},
        {"observed": "synthetic_pass"},
    )
    for patch in variants:
        modified = dict(original, **patch)
        marker.write_text(json.dumps(modified) + "\n")
        try:
            fixture_inspect(correlation, trace, marker)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError(f"Unsafe marker accepted: {patch}")
    marker.write_text(json.dumps(original) + "\n")
    return len(variants)


def identity_rejection_cases(correlation, trace, marker):
    """Reject missing, false or nonboolean Native API identity proof."""
    original = trace.read_text()
    lines = original.splitlines()
    header = json.loads(lines[0])
    for invalid in (None, False, "true", 1):
        candidate = dict(header)
        if invalid is None:
            candidate.pop("native_identity_checked", None)
        else:
            candidate["native_identity_checked"] = invalid
        lines[0] = json.dumps(candidate)
        trace.write_text("\n".join(lines) + "\n")
        try:
            fixture_inspect(correlation, trace, marker)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Unsafe identity accepted: {invalid!r}")
    trace.write_text(original)
    return 4


def page_pair_cases(correlation, folder):
    """Reject unrelated changes, accept only pinned .422 named page pairs."""
    trace = folder / "trace.jsonl"
    stamp = "2026-11-08T20:00:05Z"
    marker = marker_cli(folder, stamp)
    for source, destination in ((0, 1), (15, 7), (0, 15)):
        fake_trace(trace, [source, destination, destination, destination])
        assert fixture_inspect(correlation, trace, marker)["status"] == (
            "NO_GO_SAMPLED_PAGE_PAIR_MISMATCH")
    for source, destination in ((0, 2), (0, 7)):
        fake_trace(trace, [source, destination, destination, destination])
        assert fixture_inspect(correlation, trace, marker)["status"] == (
            "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT")
    marker = marker_cli(
        folder, stamp, from_page="Weather", to_page="Map")
    fake_trace(trace, [3, 7, 7, 7])
    assert fixture_inspect(correlation, trace, marker)["status"] == (
        "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT")
    return 6


def freshness_cases(correlation, folder):
    """Do not correlate stale page values or large sample gaps."""
    trace = folder / "trace.jsonl"
    marker = marker_cli(folder, "2026-11-08T20:00:05Z")
    fake_trace(trace, [0, 7, 7, 7])
    initial = [json.loads(x) for x in trace.read_text().splitlines()]
    cases = (
        (1, "age_s", 19),
        (2, "age_s", 20),
        (3, "gap", 20),
    )
    for mode, field, value in cases:
        rows = json.loads(json.dumps(initial))
        if field == "age_s":
            index = 1 if mode == 1 else 2
            rows[index]["age_s"]["LCD Logical Page Index"] = value
        else:
            times = (20, 25, 30)
            for index, second in enumerate(times, 2):
                rows[index]["timestamp_utc"] = (
                    f"2026-11-08T20:00:{second:02d}+00:00")
        trace.write_text("\n".join(json.dumps(x) for x in rows) + "\n")
        assert fixture_inspect(correlation, trace, marker)["status"] == (
            "NO_GO_PAGE_TELEMETRY_STALE_OR_GAPPED")
    fake_trace(trace, [0, 7, 7, 7])
    assert fixture_inspect(correlation, trace, marker)["status"] == (
        "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT")
    return len(cases) + 1


def counter_continuity_cases(correlation, folder):
    """Refuse page matches across RGB counter resets or hard restarts."""
    trace = folder / "trace.jsonl"
    marker = marker_cli(folder, "2026-11-08T20:00:05Z")
    fake_trace(trace, [0, 7, 7, 7])
    original = [json.loads(line) for line in trace.read_text().splitlines()]
    outcomes = (
        ("decrease", "NO_GO_RGB_COUNTER_DISCONTINUITY"),
        ("hard_restart", "NO_GO_RGB_HARD_RESTART_OBSERVED"),
        ("late_only", "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT"),
    )
    for name, expected in outcomes:
        rows = json.loads(json.dumps(original))
        if name == "decrease":
            rows[1]["values"][NAMES[0]] = 4
            rows[2]["values"][NAMES[0]] = 2
        if name == "hard_restart":
            for row in rows[2:-1]:
                row["values"][NAMES[1]] = 1
        if name == "late_only":
            for row in rows[2:-1]:
                row["values"][NAMES[0]] = 1
        trace.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        assert (fixture_inspect(correlation, trace, marker)["status"]
                == expected)
    return len(outcomes)


def pinned_yaml_case(correlation, folder):
    """Reject changed YAML without touching the original firmware source."""
    sample = folder / "wrong-config.yaml"
    sample.write_bytes(b"pages:\n  - id: page_wrong\n")
    try:
        correlation.page_indices(sample)
    except ValueError:
        return 1
    raise AssertionError("Altered pinned YAML unexpectedly accepted")


def cli_correlation_case(folder):
    """Verify offline analyzer creates only a fresh non-overwriting report."""
    trace = folder / "trace.jsonl"
    fake_trace(trace, [0, 7, 0, 0])
    marker = marker_cli(folder, "2026-11-08T20:00:05Z")
    output = folder / "correlation.json"
    command = [sys.executable, str(STAGED / "manual-page-correlation.py"),
               "--trace", str(trace), "--marker", str(marker),
               "--expected-trace-sha256",
               hashlib.sha256(trace.read_bytes()).hexdigest(),
               "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True,
                            timeout=15)
    if result.returncode:
        raise RuntimeError(result.stderr)
    assert json.loads(output.read_text())["status"] == (
        "SAMPLED_PAGE_CHANGE_NEAR_MANUAL_EVENT_NOT_SCANOUT")
    repeat = subprocess.run(command, capture_output=True, timeout=15)
    assert repeat.returncode != 0
    return 2


def reject(action, name):
    """Require deterministic failure for one unsafe evidence input."""
    try:
        action()
    except (ValueError, UnicodeDecodeError):
        return 1
    raise AssertionError("Unsafe owner evidence accepted: " + name)


def malformed_owner_cases(correlation, folder, trace, marker):
    """Fail closed on hidden NaN, duplicate fields and malformed JSON."""
    original = marker.read_text()
    assert original.rstrip().endswith("}")
    patches = (
        ("duplicate-owner-field", ',"observed":"not_evaluated"}'),
        ("ignored-nan", ',"unused":NaN}'),
        ("ignored-infinity", ',"unused":Infinity}'),
        ("ignored-neg-infinity", ',"unused":-Infinity}'),
        ("ignored-overflow", ',"unused":1e999}'),
        ("nested-duplicate", ',"unused":{"x":1,"x":2}}'),
        ("deep-json", ',"unused":' + "[" * 90 + "0" + "]" * 90 + "}"),
    )
    count = 0
    for name, tail in patches:
        file = folder / (name + ".json")
        file.write_text(original.rstrip()[:-1] + tail)
        count += reject(
            lambda: fixture_inspect(correlation, trace, file), name)
    invalid = folder / "invalid-utf8.json"
    invalid.write_bytes(b"\xff" + b" " * 100)
    count += reject(
        lambda: fixture_inspect(correlation, trace, invalid), "marker-utf8")
    return count


def unsafe_owner_paths(correlation, folder, trace, marker):
    """Reject linked parents and nonregular files for both evidence types."""
    link = folder / "linked-parent"
    link.symlink_to(folder, target_is_directory=True)
    fifo = folder / "fake-marker.fifo"
    os.mkfifo(fifo)
    sub = folder / "child"
    sub.mkdir()
    pairs = (
        ("marker-linked-parent", trace, link / marker.name),
        ("trace-linked-parent", link / trace.name, marker),
        ("marker-directory", trace, folder),
        ("marker-fifo", trace, fifo),
        ("marker-traversal", trace, sub / ".." / marker.name),
    )
    return sum(reject(
        lambda first=a, second=b: fixture_inspect(correlation, first, second),
        name) for name, a, b in pairs)


def trace_integrity_cases(correlation, folder, trace, marker):
    """Apply strict JSONL validation also to the saved RGB capture."""
    original = trace.read_text()
    first, *remaining = original.splitlines()
    cases = (
        ("trace-hidden-nan", ',"unused":NaN}'),
        ("trace-duplicate", ',"version":"0.115.422-dev"}'),
        ("trace-nested", ',"unused":' + "[" * 90 + "0" +
         "]" * 90 + "}"),
    )
    count = 0
    for name, tail in cases:
        changed = folder / (name + ".jsonl")
        changed.write_text(first[:-1] + tail + "\n" +
                           "\n".join(remaining) + "\n")
        count += reject(
            lambda: fixture_inspect(correlation, changed, marker), name)
    return count


def stable_evidence_digest(correlation, trace, marker):
    """Bind both hashes to original bytes despite pathname replacement."""
    original_trace, original_marker = trace.read_bytes(), marker.read_bytes()
    original = correlation.inspect_snapshot
    changed = [False]

    def swap_after_read(*args):
        trace.write_bytes(b"trace-replaced-after-snapshot")
        marker.write_bytes(b"marker-replaced-after-snapshot")
        changed[0] = True
        return original(*args)

    correlation.inspect_snapshot = swap_after_read
    try:
        report = fixture_inspect(correlation, trace, marker)
    finally:
        correlation.inspect_snapshot = original
        trace.write_bytes(original_trace)
        marker.write_bytes(original_marker)
    assert changed[0]
    assert report["trace_sha256"] == hashlib.sha256(
        original_trace).hexdigest()
    assert report["marker_sha256"] == hashlib.sha256(
        original_marker).hexdigest()
    assert report["automated_flicker_absence_proven"] is False
    return 1


def strict_saved_inputs(correlation, folder):
    """Exercise new source-only owner-marker security on synthetic evidence."""
    folder.mkdir()
    trace, marker = folder / "trace.jsonl", folder / "marker.json"
    fake_trace(trace, [0, 7, 7, 7])
    marker_cli(folder, "2026-11-08T20:00:05Z")
    count = malformed_owner_cases(correlation, folder, trace, marker)
    count += unsafe_owner_paths(correlation, folder, trace, marker)
    count += trace_integrity_cases(correlation, folder, trace, marker)
    count += stable_evidence_digest(correlation, trace, marker)
    return count


def prior_capture_binding_cases(correlation, directory):
    """Reject an altered trace against a previously recorded SHA256."""
    directory.mkdir()
    trace = directory / "original.jsonl"
    altered = directory / "altered.jsonl"
    marker = marker_cli(directory, "2026-11-08T20:00:05Z")
    fake_trace(trace, [0, 7, 7, 7])
    expected = hashlib.sha256(trace.read_bytes()).hexdigest()
    report = correlation.inspect(trace, marker, expected)
    assert report["prior_trace_sha256_matched"] is True
    assert report["trace_sha256"] == expected
    lines = trace.read_text().splitlines()
    lines[0] = lines[0][:-1] + ',"extra":"changed-saved-copy"}'
    altered.write_text("\n".join(lines) + "\n")
    cases = (("changed-copy", altered, expected),
             ("wrong-sha", trace, "0" * 64),
             ("uppercase", trace, expected.upper()),
             ("invalid-sha", trace, "missing"))
    count = 1
    for name, source, digest in cases:
        count += reject(lambda: correlation.inspect(source, marker, digest),
                        name)
    return count


def prior_capture_cli_rejection(directory):
    """Require the official CLI to refuse tampering without report output."""
    trace = directory / "original.jsonl"
    altered = directory / "altered.jsonl"
    marker = directory / "marker.json"
    expected = hashlib.sha256(trace.read_bytes()).hexdigest()
    output = directory / "should-not-exist.json"
    command = [sys.executable, str(STAGED / "manual-page-correlation.py"),
               "--trace", str(altered), "--marker", str(marker),
               "--expected-trace-sha256", expected, "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True,
                            timeout=15)
    assert result.returncode != 0 and not output.exists()
    missing = command[:]
    missing.remove("--expected-trace-sha256")
    missing.remove(expected)
    result = subprocess.run(missing, capture_output=True, text=True,
                            timeout=15)
    assert result.returncode != 0 and not output.exists()
    return 2


def direct_marker_contract(correlation: object, folder: Path) -> None:
    """Reject malformed timestamps and oversized markers before analysis."""
    folder.mkdir()
    trace = folder / "trace.jsonl"
    marker = marker_cli(folder, "2026-11-08T20:00:05Z")
    fake_trace(trace, [0, 7, 7, 7])
    original = json.loads(marker.read_text())
    for stamp in (None, 123, [], "", "x" * 49):
        marker.write_text(json.dumps(dict(original, timestamp_utc=stamp)))
        reject(lambda: fixture_inspect(correlation, trace, marker), "timestamp")
    missing = dict(original)
    del missing["timestamp_utc"]
    marker.write_text(json.dumps(missing))
    reject(lambda: fixture_inspect(correlation, trace, marker), "missing-time")
    marker.write_text(json.dumps(dict(original, note="x" * 8192)))
    reject(lambda: fixture_inspect(correlation, trace, marker), "large-marker")
    logger.info("MANUAL_PAGE_DIRECT_CONTRACT=PASS cases=7")


def main():
    """Validate source-only protocols without manufacturing device evidence."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    correlation = load_model(
        "manual_page_correlation", STAGED / "manual-page-correlation.py")
    with TemporaryDirectory(prefix="usp-manual-aba-fixture-") as directory:
        root = Path(directory)
        trace, marker = basic_cases(correlation, root)
        invalid = invalid_cases(correlation, trace, marker)
        identity = identity_rejection_cases(correlation, trace, marker)
        pair = page_pair_cases(correlation, root)
        freshness = freshness_cases(correlation, root)
        counters = counter_continuity_cases(correlation, root)
        changed_yaml = pinned_yaml_case(correlation, root)
        cli = cli_correlation_case(root)
        security = strict_saved_inputs(correlation, root / "security")
        binding = prior_capture_binding_cases(
            correlation, root / "prior-capture")
        binding += prior_capture_cli_rejection(root / "prior-capture")
        direct_marker_contract(correlation, root / "direct-contract")
    logger.info("MANUAL_PAGE_CORRELATION_NATIVE=PASS "
                "valid_cases=4 rejected={} identity_rejected={} "
                "pair_cases={} freshness_cases={} counter_cases={} "
                "yaml_rejected={} cli={} synthetic_only=True",
                invalid, identity, pair, freshness, counters,
                changed_yaml, cli)
    logger.info("MANUAL_PAGE_SAVED_INPUT_SECURITY=PASS cases={} "
                "owner_proof_generated=False", security)
    logger.info("MANUAL_PAGE_PRIOR_CAPTURE_SHA_NATIVE=PASS cases={} "
                "owner_proof_generated=False", binding)


if __name__ == "__main__":
    main()
