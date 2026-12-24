#!/usr/bin/env python3
"""Offline fixture checks for both Shelly Gen2 EM profiles."""

from importlib.util import module_from_spec, spec_from_file_location
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


def parser_module():
    """Import a reference parser without contacting any device."""
    path = Path(__file__).with_name("shelly-rpc-reference-parser.py")
    spec = spec_from_file_location("shelly_rpc_reference", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def triphase_cases(unit):
    """Select exactly one phase and reject missing or erroneous data."""
    payload = {
        "id": 0, "a_voltage": 214.1, "b_voltage": 216.2,
        "c_voltage": 217.3, "b_errors": [],
    }
    assert unit.parse_voltage(payload, "triphase", "b") == 216.2
    for mutation in (
        {"id": 1},
        {"id": True},
        {"b_voltage": 0},
        {"errors": ["phase_sequence"]},
        {"errors": "invalid"},
        {"b_voltage": None},
        {"b_voltage": float("nan")},
        {"b_voltage": -2},
        {"b_errors": ["measurement error"]},
    ):
        sample = {**payload, **mutation}
        try:
            unit.parse_voltage(sample, "triphase", "b")
        except ValueError:
            continue
        raise AssertionError(f"Invalid phase accepted: {mutation}")


def em1_cases(unit):
    """Allow a selected EM1 channel but reject invalid component identity."""
    assert unit.parse_voltage({
        "id": 2, "voltage": 215.4, "errors": [],
    }, "em1", channel=2) == 215.4
    for value in (None, False, float("inf"), "214", -1, 0):
        try:
            unit.parse_voltage({"id": 2, "voltage": value},
                               "em1", channel=2)
        except ValueError:
            continue
        raise AssertionError(f"Invalid EM1 value accepted: {value}")


def call_reference(source, output, profile="em1", selector="0"):
    """Exercise the reference-only CLI with local synthetic evidence."""
    path = Path(__file__).with_name("shelly-rpc-reference-parser.py")
    key = "--channel" if profile == "em1" else "--phase"
    return subprocess.run(
        [sys.executable, str(path), "--input", str(source),
         "--output", str(output), "--profile", profile,
         key, selector], capture_output=True, text=True, timeout=15)


def bad_rpc_bytes(original, phase_sample):
    """Create ambiguous inputs without generating an owner observation."""
    base = original.decode()
    three = phase_sample.decode()
    nested = (base[:-1] + ',"extra":{"a":1,"a":2}}').encode()
    deep = (base[:-1] + ',"extra":' + '[' * 80 +
            '0' + ']' * 80 + '}').encode()
    return (
        ("duplicate-voltage", base.replace(
            '"voltage":221.8', '"voltage":185,"voltage":221.8').encode()),
        ("duplicate-id", base.replace(
            '"id":0', '"id":1,"id":0').encode()),
        ("nested-duplicate", nested),
        ("unused-nan", (base[:-1] + ',"extra":NaN}').encode()),
        ("unused-infinity", (base[:-1] + ',"extra":Infinity}').encode()),
        ("overflow-exponent", (base[:-1] + ',"extra":1e999}').encode()),
        ("nonutf8", b'\xff' + original),
        ("truncated", original[:19]),
        ("oversized", original + b' ' * 65537),
        ("too-deep", deep),
        ("triplicate-phase", three.replace(
            '"b_voltage":217.0',
            '"b_voltage":185,"b_voltage":217.0').encode()),
    )


def unsafe_rpc_paths(root, original):
    """Test nofollow against a final link, linked parent, FIFO, and dir."""
    link = root / "linked.json"
    link.symlink_to(original)
    parent = root / "linked-parent"
    parent.symlink_to(root, target_is_directory=True)
    fifo = root / "input.fifo"
    os.mkfifo(fifo)
    return (("linked-file", link),
            ("linked-parent", parent / original.name),
            ("fifo", fifo), ("directory", root))


def strict_reference_cli_cases():
    """Check both profile snapshots and fail closed on malformed inputs."""
    normal = b'{"id":0,"voltage":221.8,"errors":[]}'
    phase = (b'{"id":0,"a_voltage":216.0,'
             b'"b_voltage":217.0,"c_voltage":218.0}')
    with TemporaryDirectory(prefix="usp-future-em-json-qa-") as folder:
        root = Path(folder)
        source = root / "normal.json"
        source.write_bytes(normal)
        target = root / "valid.json"
        result = call_reference(source, target)
        assert result.returncode == 0, result.stderr
        report = json.loads(target.read_text())
        assert report["input_sha256"] == sha256(normal).hexdigest()
        assert report["strict_saved_json_verified"] is True
        assert report["physical_model_accepted"] is False
        assert report["device_contacted"] is False
        phase_source = root / "three.json"
        phase_source.write_bytes(phase)
        phase_target = root / "three-result.json"
        result = call_reference(
            phase_source, phase_target, "triphase", "b")
        assert result.returncode == 0, result.stderr
        assert json.loads(phase_target.read_text())["voltage"] == 217.0
        return 2 + unsafe_rpc_cli_cases(root, source, normal, phase)


def unsafe_rpc_cli_cases(root, original, normal, phase):
    """Refuse malformed content and special paths without writing output."""
    bad = []
    for name, content in bad_rpc_bytes(normal, phase):
        source = root / (name + ".json")
        source.write_bytes(content)
        bad.append((name, source))
    bad.extend(unsafe_rpc_paths(root, original))
    for name, source in bad:
        output = root / (name + "-refused.json")
        mode = "triphase" if name == "triplicate-phase" else "em1"
        selected = "b" if mode == "triphase" else "0"
        attempt = call_reference(source, output, mode, selected)
        assert attempt.returncode != 0, (name, attempt.stderr)
        assert not output.exists(), name
    return len(bad)


def main():
    """Run isolated payload tests for future source implementation."""
    unit = parser_module()
    triphase_cases(unit)
    em1_cases(unit)
    strict = strict_reference_cli_cases()
    logger.info(
        "SHELLY_RPC_REFERENCE_STRICT_JSON_NATIVE=PASS cases={} no_network",
        strict)
    logger.info("SHELLY_RPC_REFERENCE_NATIVE=PASS triphase em1 failclosed")


if __name__ == "__main__":
    main()
