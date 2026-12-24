#!/usr/bin/env python3
"""Check Python/C++ Shelly voltage parser parity with offline fixtures."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (ROOT / "firmware/.esphome/build/ukraine-status-panel/"
           "managed_components/bblanchon__arduinojson/src")
HEADER = ROOT / "prototypes/shelly-multimodel"
SOURCE = ROOT / "tests/shelly-rpc-stage-cli.cpp"
PYTHON = ROOT / "tests/shelly-rpc-reference-parser.py"


def load_reference():
    """Use the same source-only Python reference used by native QA."""
    spec = spec_from_file_location("shelly_py_ref", PYTHON)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixtures():
    """Create deterministic valid and invalid component/phase responses."""
    tri = {"id": 0, "a_voltage": 210.4, "b_voltage": 212.7,
           "c_voltage": 213.6, "a_errors": [], "b_errors": []}
    mono = {"id": 2, "voltage": 214.5, "errors": []}
    cases = [("TRIPHASE", 0, phase, tri) for phase in (0, 1, 2)]
    cases.extend([
        ("TRIPHASE", 1, 1, tri),
        ("TRIPHASE", 0, -1, tri),
        ("TRIPHASE", 0, 3, tri),
        ("TRIPHASE", 0, 1, {**tri, "b_voltage": None}),
        ("TRIPHASE", 0, 1, {**tri, "b_voltage": 0}),
        ("TRIPHASE", 0, 1, {**tri, "b_voltage": -1}),
        ("TRIPHASE", 0, 1, {**tri, "b_voltage": "214"}),
        ("TRIPHASE", 0, 1, {**tri, "id": True}),
        ("TRIPHASE", 0, 1, {**tri, "b_errors": ["meter"]}),
        ("TRIPHASE", 0, 1, {**tri, "errors": ["ct_type_not_set"]}),
        ("TRIPHASE", 0, 1, {**tri, "b_errors": "wrong"}),
        ("EM1", 2, -1, mono),
        ("EM1", 0, -1, mono),
        ("EM1", 2, 1, mono),
        ("EM1", 2, -1, {**mono, "voltage": False}),
        ("EM1", 2, -1, {**mono, "voltage": 0}),
        ("EM1", 2, -1, {**mono, "errors": ["meter"]}),
    ])
    return cases


def check_case(reference, binary, temp, index, entry):
    """Require equal pass/fail and voltage across both parser paths."""
    profile, component, phase, payload = entry
    path = Path(temp) / f"sample-{index:02d}.json"
    path.write_text(json.dumps(payload))
    result = subprocess.run([str(binary), str(path), profile,
                             str(component), str(phase)],
                            capture_output=True, text=True, timeout=10)
    try:
        selected = "abc"[phase] if 0 <= phase < 3 else None
        voltage = reference.parse_voltage(
            payload, profile.lower(), phase=selected,
            channel=component if profile == "EM1" else None,
            component=component if profile == "TRIPHASE" else 0)
        expected = True
    except ValueError:
        expected, voltage = False, None
    assert (result.returncode == 0) == expected, (
        profile, component, phase, index, result.returncode)
    if expected:
        assert abs(float(result.stdout.strip()) - voltage) < 0.02


def ambiguous_raw_cases():
    """Cover duplicate values that cannot exist in Python dict fixtures."""
    return (
        ("em1-voltage", "EM1", 0, -1,
         b'{"id":0,"voltage":185,"voltage":221.8}'),
        ("em1-id", "EM1", 0, -1,
         b'{"id":1,"id":0,"voltage":221.8}'),
        ("em1-nested", "EM1", 0, -1,
         b'{"id":0,"voltage":221.8,"x":{"a":1,"a":2}}'),
        ("em1-array-nested", "EM1", 0, -1,
         b'{"id":0,"voltage":221.8,"a":[{"k":1,"k":2}]}'),
        ("em1-escaped-name", "EM1", 0, -1,
         b'{"id":0,"voltage":221.8,"vol\\u0074age":222.0}'),
        ("em1-errors", "EM1", 0, -1,
         b'{"id":0,"voltage":221.8,"errors":["bad"],"errors":[]}'),
        ("triphase-voltage", "TRIPHASE", 0, 1,
         b'{"id":0,"b_voltage":180,"b_voltage":217}'),
        ("triphase-errors", "TRIPHASE", 0, 1,
         b'{"id":0,"b_voltage":217,"b_errors":["bad"],'
         b'"b_errors":[]}'),
    )


def check_raw_invalid(binary, directory):
    """Require both C++ and saved Python reference CLI to reject inputs."""
    for name, profile, component, phase, body in ambiguous_raw_cases():
        source = Path(directory) / (name + ".json")
        output = Path(directory) / (name + "-report.json")
        source.write_bytes(body)
        native = subprocess.run(
            [str(binary), str(source), profile, str(component), str(phase)],
            capture_output=True, text=True, timeout=10)
        assert native.returncode != 0, name
        selector = (["--channel", str(component)] if profile == "EM1"
                    else ["--phase", "abc"[phase]])
        reference = subprocess.run(
            [sys.executable, str(PYTHON), "--input", str(source),
             "--output", str(output), "--profile", profile.lower(),
             *selector], capture_output=True, text=True, timeout=10)
        assert reference.returncode != 0, name
        assert not output.exists(), name
    return len(ambiguous_raw_cases())


def unsafe_input_cases(binary, directory):
    """Reject special, oversized, and linked test files without blocking."""
    root = Path(directory)
    valid = root / "file-input-valid.json"
    valid.write_text('{"id":0,"voltage":221.8}')
    link = root / "linked-file.json"
    link.symlink_to(valid)
    ancestor = root / "linked-directory"
    ancestor.symlink_to(root, target_is_directory=True)
    fifo = root / "input.fifo"
    os.mkfifo(fifo)
    oversized = root / "oversized.json"
    oversized.write_bytes(b' ' * 2049)
    empty = root / "empty.json"
    empty.touch()
    cases = (
        ("final-symlink", link), ("ancestor-symlink", ancestor / valid.name),
        ("fifo", fifo), ("directory", root),
        ("oversized", oversized), ("empty", empty),
        ("path-dotdot", root / "child" / ".." / valid.name),
        ("absent", root / "missing.json"),
    )
    for name, source in cases:
        test = subprocess.run(
            [str(binary), str(source), "EM1", "0", "-1"],
            capture_output=True, text=True, timeout=4)
        assert test.returncode != 0, name
        assert not test.stdout, name
    success = subprocess.run(
        [str(binary), str(valid), "EM1", "0", "-1"],
        capture_output=True, text=True, timeout=4)
    assert success.returncode == 0
    assert abs(float(success.stdout) - 221.8) < 0.01
    return len(cases) + 1 + boundary_input_case(binary, root, valid)


def boundary_input_case(binary, root, valid):
    """Confirm a regular JSON file at the exact 2048-byte limit."""
    boundary = root / "exact-2048.json"
    payload = valid.read_bytes()
    boundary.write_bytes(payload + b" " * (2048 - len(payload)))
    test = subprocess.run(
        [str(binary), str(boundary), "EM1", "0", "-1"],
        capture_output=True, text=True, timeout=4)
    assert test.returncode == 0
    assert abs(float(test.stdout) - 221.8) < 0.01
    return 1


def numeric_selector_cases(binary, directory):
    """Reject noncanonical and out-of-range CLI channel/phase values."""
    root = Path(directory)
    mono = root / "canonical-em1.json"
    mono.write_text('{"id":0,"voltage":221.8}')
    three = root / "canonical-triphase.json"
    three.write_text('{"id":0,"b_voltage":217.0}')
    bad = ("4294967296", "4294967297", "18446744073709551616",
           "-4294967296", "-2147483649", "-1", "3", "100",
           "00", "01", "+0", "+1", " 0", "0 ", "0.0", "0x0",
           "1e0", "abc", "", "--", "1\n")
    for value in bad:
        invalid = ((mono, "EM1", value, "-1"),
                   (three, "TRIPHASE", "0", value))
        for source, mode, component, phase in invalid:
            attempt = subprocess.run(
                [str(binary), str(source), mode, component, phase],
                capture_output=True, text=True, timeout=4)
            assert attempt.returncode == 3, (value, mode, attempt.stderr)
            assert not attempt.stdout
    allowed = ((mono, "EM1", "0", "-1"),
               (three, "TRIPHASE", "0", "1"))
    for source, mode, component, phase in allowed:
        result = subprocess.run(
            [str(binary), str(source), mode, component, phase],
            capture_output=True, text=True, timeout=4)
        assert result.returncode == 0
    return len(bad) * 2 + 2


def main():
    """Build stage CLI with UBSan, compare twenty isolated cases."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    compiler = shutil.which("g++")
    if not compiler or not (INCLUDE / "ArduinoJson.h").is_file():
        raise RuntimeError("Pinned ArduinoJson or g++ missing")
    with TemporaryDirectory(prefix="usp-shelly-parity-") as directory:
        binary = Path(directory) / "stage-cli"
        subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all",
                        "-I", str(INCLUDE), "-I", str(HEADER),
                        str(SOURCE), "-o", str(binary)],
                       check=True, timeout=90)
        reference = load_reference()
        for index, entry in enumerate(fixtures()):
            check_case(reference, binary, directory, index, entry)
        raw_cases = check_raw_invalid(binary, directory)
        safe_cases = unsafe_input_cases(binary, directory)
        selectors = numeric_selector_cases(binary, directory)
    logger.info("SHELLY_CPP_CLI_ARG_RANGE_NATIVE=PASS cases={}", selectors)
    logger.info("SHELLY_CPP_CLI_SAFE_FILE_NATIVE=PASS cases={}", safe_cases)
    logger.info("SHELLY_CPP_PY_RAW_DUPLICATE_PARITY=PASS cases={}", raw_cases)
    logger.info("SHELLY_CPP_PY_PARITY=PASS cases={}", len(fixtures()))


if __name__ == "__main__":
    main()
