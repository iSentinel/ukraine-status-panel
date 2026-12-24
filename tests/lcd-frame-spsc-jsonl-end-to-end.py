#!/usr/bin/env python3
"""Validate synthetic SPSC C++ export through the strict JSONL parser."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/lcd-frame-spsc-jsonl-export-host.cpp"


def load_analyzer():
    """Reuse the project parser, without accessing an ESP32."""
    file = ROOT / "scripts/lcd-frame-event-correlate.py"
    spec = spec_from_file_location("lcd_spsc_jsonl_analyzer", file)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_host(directory):
    """Compile the synthetic exporter using host sanitizers."""
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError("g++ required")
    target = Path(directory) / "lcd-spsc-jsonl"
    command = [
        compiler, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror",
        "-pthread", "-fsanitize=address,undefined",
        "-fno-sanitize-recover=all",
        "-I", str(ROOT / "tests/future"), str(SOURCE), "-o", str(target),
    ]
    subprocess.run(command, check=True, capture_output=True,
                   text=True, timeout=75)
    return target


def analyze_case(model, binary, directory, mode):
    """Verify exporter loss and strict analyzer status agree."""
    result = subprocess.run([str(binary), mode], check=True,
                            capture_output=True, text=True, timeout=25)
    file = Path(directory) / (mode + ".jsonl")
    file.write_text(result.stdout)
    meta, events, footer = model.read_events(file)
    report = model.analyze(meta, events, footer=footer)
    assert not report["may_accept_firmware"]
    assert not report["actual_device_trace_authenticated"]
    expected = 16 if mode == "overflow" else 0
    assert footer["dropped_events"] == expected
    assert footer["capture_complete"] == (expected == 0)
    assert len(events) == (64 if expected else 3)
    assert report["dropped_events"] == expected
    if expected:
        assert report["status"] == "INCOMPLETE_CAPTURE"
        assert "capture_event_loss" in report["anomalies"]
    else:
        assert report["status"] == "HOST_ANALYSIS_ONLY"
    return file


def main():
    """Run reproducible host-only exporter-to-analyzer tests."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model = load_analyzer()
    with TemporaryDirectory(prefix="usp-lcd-spsc-e2e-") as folder:
        binary = build_host(folder)
        normal = analyze_case(model, binary, folder, "complete")
        overflow = analyze_case(model, binary, folder, "overflow")
        rows = [json.loads(row) for row in overflow.read_text().splitlines()]
        rows.pop()
        overflow.write_text("\n".join(json.dumps(row) for row in rows))
        try:
            model.read_events(overflow)
        except ValueError:
            pass
        else:
            raise AssertionError("Truncated producer evidence accepted")
        assert len(normal.read_text().splitlines()) == 5
    logger.info("LCD_SPSC_JSONL_END_TO_END=PASS cases=3 "
                "synth_only=True runtime_integrated=False")


if __name__ == "__main__":
    main()
