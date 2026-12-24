#!/usr/bin/env python3
"""Synthetic-only contract tests for future Shelly 3EM capture validation."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger

TOOL = Path(__file__).with_name("shelly-pro3em-capture-gate.py")
MODELS = ("SPEM-003CEBEU", "SPEM-003CEBEU63")
SENTINEL = "PRIVATE_TEST_TOKEN_NEVER_EXPORT_3CT63"


def base_capture(model=MODELS[1], profile="triphase"):
    """Create a simulated capture, not actual meter observations."""
    rpc = {"id": 0, "a_voltage": 222.1, "b_voltage": 223.2,
           "c_voltage": 224.3, "a_errors": [], "b_errors": [],
           "c_errors": [], "private_token": SENTINEL}
    method = "EM.GetStatus"
    if profile == "monophase":
        rpc = [{"id": number, "voltage": 222.1 + number}
               for number in range(3)]
        method = "EM1.GetStatus"
    return {
        "schema": "usp-shelly-readonly-capture-v1",
        "source": "saved_readonly_rpc",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "model": model, "gen": 2, "profile": profile,
        "http_status": 200, "rpc_method": method, "rpc_status": rpc,
    }


def run_case(work, name, payload, expected, model=MODELS[1]):
    """Run exact CLI without external connections or device side effects."""
    source = work / (name + "-input.json")
    target = work / (name + "-report.json")
    source.write_text(json.dumps(payload, allow_nan=True))
    command = [sys.executable, str(TOOL), "--input", str(source),
               "--output", str(target), "--expected-model", model]
    child = subprocess.run(command, text=True, capture_output=True,
                           timeout=15, check=False)
    report = json.loads(target.read_text())
    assert child.returncode == (0 if expected else 2), name
    assert report["hardware_accepted"] is False, name
    assert report["device_contacted"] is False, name
    assert report["ota_performed"] is False, name
    assert SENTINEL not in target.read_text(), name
    assert SENTINEL not in child.stdout + child.stderr, name
    if expected:
        assert report["status"] == (
            "PASS_CAPTURE_SCHEMA_ONLY_HARDWARE_NOT_ACCEPTED"), name
        assert report["phase_count"] == 3, name
    else:
        assert report["status"] == "NO_GO_CAPTURE_QUALITY", name
    return 1


def valid_cases(work):
    """Validate simulated triphase models and monophase Pro 3EM."""
    count = 0
    for model in MODELS:
        count += run_case(work, "positive-" + model,
                          base_capture(model=model), True, model)
    count += run_case(work, "positive-monophase",
                      base_capture(MODELS[0], "monophase"), True, MODELS[0])
    return count


def header_cases(work):
    """Reject spoofed model, Gen2, profile, HTTP and RPC routing."""
    cases = (
        ("schema", "unknown"),
        ("source", "unknown"),
        ("model", "SPEM-002CEBEU50"),
        ("gen", True),
        ("gen", 3),
        ("profile", "none"),
        ("profile", "monophase"),
        ("http_status", 401),
        ("http_status", True),
        ("rpc_method", "EM1.GetStatus"),
        ("captured_at", "2026-11-09T19:00:00"),
        ("captured_at", "bad-time"),
    )
    count = 0
    for index, (key, value) in enumerate(cases):
        capture = base_capture()
        capture[key] = value
        count += run_case(work, "header-" + str(index), capture, False)
    return count


def time_cases(work):
    """Reject stale captures and distant future timestamps."""
    count = 0
    for name, seconds in (("stale", -3600), ("future", 3600)):
        capture = base_capture()
        capture["captured_at"] = (
            datetime.now(timezone.utc) + timedelta(seconds=seconds)
        ).isoformat()
        count += run_case(work, name, capture, False)
    return count


def measurement_cases(work):
    """Reject missing, malformed, stale-like and mixed-phase RPC payloads."""
    mutations = (
        ("id", 1),
        ("id", True),
        ("a_voltage", None),
        ("b_voltage", float("nan")),
        ("b_voltage", 0),
        ("c_voltage", -210),
        ("c_voltage", "213.3"),
        ("b_errors", ["invalid"]),
        ("errors", ["offline"]),
    )
    count = 0
    for index, (key, value) in enumerate(mutations):
        capture = base_capture()
        capture["rpc_status"][key] = value
        count += run_case(work, "measurement-" + str(index), capture, False)
    capture = base_capture()
    capture["rpc_status"].pop("a_voltage")
    count += run_case(work, "missing-phase", capture, False)
    return count


def integrity_cases(work):
    """Reject duplicate keys and unsupported top-level fields."""
    capture = base_capture()
    capture["owner_release_approval"] = True
    count = run_case(work, "fake-approval", capture, False)
    capture = base_capture()
    capture["rpc_status"]["a_voltage"] = False
    count += run_case(work, "bool-phase", capture, False)
    capture = base_capture(MODELS[0], "monophase")
    capture["rpc_status"][1]["id"] = 0
    count += run_case(work, "wrong-channel", capture, False, MODELS[0])
    capture = base_capture(MODELS[0], "monophase")
    capture["rpc_status"][2]["errors"] = ["bad"]
    count += run_case(work, "bad-channel", capture, False, MODELS[0])
    capture = base_capture()
    count += run_case(work, "wrong-expected-model", capture, False, MODELS[0])
    return count


def duplicate_case(work):
    """Demonstrate duplicate JSON rejection without leaking input."""
    capture = base_capture()
    source = work / "duplicate-input.json"
    target = work / "duplicate-report.json"
    raw = json.dumps(capture)
    raw = raw.replace('"gen": 2,', '"gen": 2, "gen": 2,', 1)
    source.write_text(raw)
    result = subprocess.run(
        [sys.executable, str(TOOL), "--input", str(source),
         "--output", str(target), "--expected-model", MODELS[1]],
        capture_output=True, text=True, timeout=15, check=False,
    )
    report = json.loads(target.read_text())
    assert result.returncode == 2
    assert report["reason"] == "DUPLICATE_JSON_KEY"
    return 1


def raw_input_case(work, name, source, reason):
    """Reject an unsafe file without reporting its raw contents."""
    target = work / (name + "-security-report.json")
    command = [sys.executable, str(TOOL), "--input", str(source),
               "--output", str(target), "--expected-model", MODELS[1]]
    child = subprocess.run(command, capture_output=True, text=True,
                           timeout=15, check=False)
    report = json.loads(target.read_text())
    assert child.returncode == 2, name
    assert report["status"] == "NO_GO_CAPTURE_QUALITY", name
    assert report["reason"] == reason, (name, report["reason"])
    assert report["hardware_accepted"] is False, name
    assert report["device_contacted"] is False, name
    assert SENTINEL not in target.read_text(), name
    assert SENTINEL not in child.stdout + child.stderr, name
    return 1


def unsafe_path_cases(work):
    """Reject links, FIFO, directories, parent traversal and missing file."""
    real = work / "real"
    real.mkdir()
    (real / "sample.json").write_text(json.dumps(base_capture()))
    linked_file = work / "linked-input.json"
    linked_file.symlink_to(real / "sample.json")
    linked_dir = work / "linked-directory"
    linked_dir.symlink_to(real, target_is_directory=True)
    fifo = work / "input-fifo"
    os.mkfifo(fifo)
    cases = (
        ("linked-file", linked_file, "INPUT_MISSING_OR_LINKED"),
        ("linked-parent", linked_dir / "sample.json",
         "INPUT_MISSING_OR_LINKED"),
        ("fifo", fifo, "INPUT_NOT_REGULAR"),
        ("directory", real, "INPUT_NOT_REGULAR"),
        ("missing", work / "missing.json", "INPUT_MISSING_OR_LINKED"),
        ("traversal", real / ".." / "real" / "sample.json",
         "INPUT_UNSAFE_PATH"),
    )
    return sum(raw_input_case(work, *case) for case in cases)


def invalid_file_cases(work):
    """Reject empty, oversized and invalidly encoded captures."""
    source_cases = (
        ("empty", b"", "INPUT_SIZE_INVALID"),
        ("one-byte", b"{", "INPUT_SIZE_INVALID"),
        ("oversize", b"{" + b" " * 16384, "INPUT_SIZE_INVALID"),
        ("bad-utf8", b"\xff\xfe", "INPUT_JSON_INVALID"),
        ("malformed", b"{{", "INPUT_JSON_INVALID"),
        ("array", b"[]", "CAPTURE_SCHEMA_FIELDS_INVALID"),
    )
    count = 0
    for name, payload, error in source_cases:
        file = work / (name + "-raw.json")
        file.write_bytes(payload)
        count += raw_input_case(work, name, file, error)
    return count


def nested_duplicate_case(work):
    """Reject duplicate meter values within the nested RPC response."""
    raw = json.dumps(base_capture())
    raw = raw.replace('"a_voltage": 222.1,',
                      '"a_voltage": 222.1, "a_voltage": 222.1,', 1)
    path = work / "nested-duplicate.json"
    path.write_text(raw)
    return raw_input_case(work, "nested-duplicate", path,
                          "DUPLICATE_JSON_KEY")


def malformed_numeric_json_cases(work):
    """Reject NaN, Infinity and oversized exponent in unused RPC fields."""
    capture = json.dumps(base_capture())
    old = '"c_voltage": 224.3'
    assert capture.count(old) == 1
    cases = (
        ("constant-nan", "NaN", "INPUT_NONSTANDARD_JSON_CONSTANT"),
        ("constant-inf", "Infinity", "INPUT_NONSTANDARD_JSON_CONSTANT"),
        ("constant-neginf", "-Infinity",
         "INPUT_NONSTANDARD_JSON_CONSTANT"),
        ("overflow-exponent", "1e999", "INPUT_NONFINITE_JSON_NUMBER"),
    )
    count = 0
    for name, value, reason in cases:
        input_path = work / (name + "-raw.json")
        input_path.write_text(capture.replace(
            old, old + ', "unused": ' + value))
        count += raw_input_case(work, name, input_path, reason)
    return count


def nesting_boundary_cases(work):
    """Enforce parser depth without misreading quoted JSON delimiters."""
    capture = json.dumps(base_capture())
    old = '"c_voltage": 224.3'
    assert capture.count(old) == 1
    huge = "[" * 34 + "0" + "]" * 34
    file = work / "nested-too-deep.json"
    file.write_text(capture.replace(old, old + ', "unused": ' + huge))
    count = raw_input_case(work, "nested-too-deep", file,
                           "INPUT_JSON_TOO_DEEP")
    legal = base_capture()
    legal["rpc_status"]["unused"] = "[" * 100 + '"quoted"' + "]" * 100
    count += run_case(work, "brackets-inside-json-string", legal, True)
    legal = base_capture()
    element = 0
    for unused in range(28):
        element = [element]
    legal["rpc_status"]["unused"] = element
    count += run_case(work, "moderate-valid-json-depth", legal, True)
    return count


def main():
    """Execute synthetic tests and report total without hardware contact."""
    count = 0
    with TemporaryDirectory(prefix="usp-pro3em-capture-") as directory:
        work = Path(directory)
        count += valid_cases(work)
        count += header_cases(work)
        count += time_cases(work)
        count += measurement_cases(work)
        count += integrity_cases(work)
        count += duplicate_case(work)
        count += unsafe_path_cases(work)
        count += invalid_file_cases(work)
        count += nested_duplicate_case(work)
        count += malformed_numeric_json_cases(work)
        count += nesting_boundary_cases(work)
    logger.info(
        "SHELLY_PRO3EM_CAPTURE_GATE_NATIVE=PASS cases={} synthetic_only=1",
        count,
    )


if __name__ == "__main__":
    main()
