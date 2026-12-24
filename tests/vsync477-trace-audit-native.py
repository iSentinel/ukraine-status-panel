#!/usr/bin/env python3
"""Exercise isolated VSYNC trace validation with no device access."""

import argparse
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

from loguru import logger

SOURCE = Path(__file__).with_name("vsync477-trace-audit.py")


def load() -> ModuleType:
    """Load the offline analyzer without invoking its CLI."""
    spec = spec_from_file_location("vsync477_native", SOURCE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(module: ModuleType) -> bytes:
    """Make a synthetic 610-second sequence spanning a uint32 wrap."""
    start = module.MASK - 100
    header = {"kind": "meta", "schema": "usp-vsync477-v1",
              "source": "synthetic_host", "version": "0.115.477-dev"}
    events = [{"seq": i + 1, "tick_us": (start + i * 1000000) & module.MASK,
               "event": "end" if i == 610 else "vsync"} for i in range(611)]
    data = b"".join((json.dumps(row) + "\n").encode() for row in events)
    footer = {"kind": "summary", "outcome": "COMPLETE", "count": len(events),
              "dropped": 0, "events_sha256": sha256(data).hexdigest()}
    return (json.dumps(header) + "\n").encode() + data + (
        json.dumps(footer) + "\n").encode()


def malformed(module: ModuleType, raw: bytes) -> int:
    """Reject incorrect schema, encoding, nesting and numeric aliases."""
    check = TestCase()
    cases = (raw[:-1], raw.replace(b'"seq": 1,', b'"seq": true,', 1),
             raw.replace(b'"seq": 1,', b'"seq": 1.0,', 1),
             raw.replace(b'"seq": 1,', b'"seq": 1e999,', 1),
             raw.replace(b'"seq": 1,', b'"seq": 1, "seq": 1,', 1),
             raw.replace(b'"synthetic_host"', b'"actual_device"', 1),
             b"\xff" + raw, b"[" * 1500 + b"0" + b"]" * 1500 + b"\n"
             + raw, raw.replace(b'"dropped": 0', b'"dropped": 1', 1))
    for case in cases:
        with check.assertRaises(ValueError):
            module.audit(case)
    return len(cases)


def filesystem(module: ModuleType, raw: bytes) -> int:
    """Reject unsafe input paths and publish only one private report."""
    check = TestCase()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "trace.jsonl"
        source.write_bytes(raw)
        link = root / "link"
        link.symlink_to(source)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        empty = root / "empty"
        empty.touch()
        huge = root / "huge"
        huge.write_bytes(b"x" * (module.MAX_BYTES + 1))
        for path in (link, fifo, empty, huge, root, root / "missing"):
            with check.assertRaises(ValueError):
                module.source_bytes(path)
        output = root / "report.json"
        args = [sys.executable, str(SOURCE), "--input", str(source),
                "--output", str(output)]
        check.assertEqual(subprocess.run(args, capture_output=True,
                                         timeout=10).returncode, 0)
        check.assertEqual(output.stat().st_mode & 0o777, 0o600)
        original = output.read_bytes()
        check.assertEqual(subprocess.run(args, capture_output=True,
                                         timeout=10).returncode, 2)
        check.assertEqual(output.read_bytes(), original)
        source.write_bytes(b"PRIVATE_CANARY_INVALID_JSON")
        args[-1] = str(root / "invalid.json")
        result = subprocess.run(args, capture_output=True, timeout=10)
        check.assertEqual(result.returncode, 2)
        check.assertNotIn(b"PRIVATE_CANARY", result.stderr)
        check.assertFalse(Path(args[-1]).exists())
    return 9


def main() -> None:
    """Run scoped host regression with explicit nonphysical result."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    raw = fixture(module)
    report = module.audit(raw)
    check = TestCase()
    check.assertEqual(report["elapsed_us"], 610000000)
    check.assertFalse(report["release_go"])
    check.assertFalse(report["actual_device_trace"])
    cases = 1 + malformed(module, raw) + filesystem(module, raw)
    logger.info("VSYNC477_TRACE_AUDIT_NATIVE=PASS cases={} no_device=True",
                cases)


if __name__ == "__main__":
    main()
