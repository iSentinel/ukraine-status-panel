#!/usr/bin/env python3
"""Offline fixture checks for sparse saved UART LVGL trace analysis."""

import importlib.util
import argparse
import os
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase

from loguru import logger


def module() -> ModuleType:
    """Import the analyzer without parsing command-line arguments."""
    path = Path(__file__).with_name("lcd-uart-refresh-analyze.py")
    spec = importlib.util.spec_from_file_location("lcd_uart", path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def test_parse(unit: ModuleType) -> None:
    """Parse ANSI-coloured fields and handle malformed numeric entries."""
    line = ("\x1b[0;32m[I][lvgl:1903]: LVGL_REFRESH_PROFILE seq=5 "
            "handler_ms=140 pre_ms=45 render_ms=95 ready_seen=YES\x1b[0m")
    row = unit.line_record(line)
    assert row["handler_ms"] == 140 and row["seq"] == 5
    assert row["ready_seen"] == "YES"
    assert unit.line_record("LVGL_REFRESH_PROFILE seq=x handler_ms=40") is None
    assert unit.line_record("unrelated log") is None
    assert unit.percentile([5, 20, 50], 95) == 50


def test_log_summary(unit: ModuleType) -> None:
    """Separate cold first paint from runtime and reject missing ready."""
    entries = [
        "LVGL_REFRESH_PROFILE seq=0 handler_ms=1762 ready_seen=YES",
        "LVGL_REFRESH_PROFILE seq=200 handler_ms=88 ready_seen=YES",
        "LVGL_REFRESH_PROFILE seq=300 handler_ms=120 ready_seen=NO",
        "LVGL_FLUSH_WAIT_PROFILE seq=1 wait_ms=7 complete=YES",
        "LVGL_FLUSH_SUBMIT_PROFILE seq=1 submit_ms=2 ok=YES",
    ]
    with TemporaryDirectory() as temporary:
        path = Path(temporary) / "uart.log"
        path.write_text("\n".join(entries) + "\n")
        report = unit.summarize([unit.read_log(path)])
    assert report["startup_handler_ms"]["max"] == 1762
    assert report["runtime_handler_ms"]["count"] == 2
    assert report["runtime_handler_ms"]["max"] == 120
    assert report["profiles_without_ready"] == 1
    assert report["profiles_ready_unknown"] == 0
    assert report["flush_wait_incomplete"] == 0
    assert report["flush_submit_failed"] == 0


def test_snapshot(unit: ModuleType) -> None:
    """Refuse ambiguous timing fields and unsafe saved file types."""
    check = TestCase()
    for tail in ("seq=1 seq=2 handler_ms=5", "seq=-1 handler_ms=5",
                 "seq=1 handler_ms=-5", "seq=1 handler_ms=4294967296"):
        check.assertIsNone(unit.line_record("LVGL_REFRESH_PROFILE " + tail))
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "log"
        source.write_bytes(b"LVGL_REFRESH_PROFILE seq=1 handler_ms=5")
        check.assertEqual(unit.read_log(source)["bytes"], source.stat().st_size)
        link = root / "link"
        link.symlink_to(source)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        empty = root / "empty"
        empty.touch()
        huge = root / "huge"
        with huge.open("wb") as stream:
            stream.truncate(unit.MAX_LOG_BYTES + 1)
        for path in (link, fifo, empty, huge, root, root / "missing"):
            with check.assertRaises(ValueError):
                unit.source_bytes(path)
    logger.info("UART_LCD_SNAPSHOT_NATIVE=PASS cases=11")


def cli_publication(unit: ModuleType) -> None:
    """Exercise the real offline CLI with exclusive report publication."""
    check = TestCase()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "saved.log"
        output = root / "report.json"
        source.write_bytes(b"LVGL_REFRESH_PROFILE seq=200 handler_ms=88 ready_seen=YES\n")
        command = [sys.executable, str(Path(unit.__file__)),
                   "--log", str(source), "--output", str(output)]
        result = subprocess.run(command, capture_output=True, timeout=20)
        check.assertEqual(result.returncode, 0)
        raw = output.read_bytes()
        report = json.loads(raw)
        check.assertEqual(report, unit.summarize([unit.read_log(source)]))
        check.assertEqual(report["file_evidence"][0]["sha256"],
                          sha256(source.read_bytes()).hexdigest())
        check.assertEqual(output.stat().st_mode & 0o777, 0o600)
        repeat = subprocess.run(command, capture_output=True, timeout=20)
        check.assertEqual(repeat.returncode, 2)
        check.assertEqual(output.read_bytes(), raw)
        check.assertIn("NOT_VISUAL_ACCEPTANCE", report["status"])


def cli_rejection(unit: ModuleType) -> None:
    """Reject unsafe input and excessive input count without a report."""
    check = TestCase()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "saved.log"
        source.write_text("LVGL_REFRESH_PROFILE seq=200 handler_ms=88")
        alias = root / "alias.log"
        alias.symlink_to(source)
        fifo = root / "fifo"
        os.mkfifo(fifo)
        output = root / "report.json"
        for paths in ([alias], [fifo], [source] * (unit.MAX_LOGS + 1)):
            command = [sys.executable, str(Path(unit.__file__)),
                       "--output", str(output)]
            for path in paths:
                command.extend(["--log", str(path)])
            result = subprocess.run(command, capture_output=True, timeout=20)
            check.assertEqual(result.returncode, 2)
            check.assertFalse(output.exists())
    logger.info("UART_LCD_CLI_NATIVE=PASS cases=5")


def main() -> None:
    """Run without device access or serial ports."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    unit = module()
    test_parse(unit)
    test_log_summary(unit)
    test_snapshot(unit)
    cli_publication(unit)
    cli_rejection(unit)
    logger.info("UART_LCD_ANALYSIS_NATIVE=PASS ansi sparse startup runtime")


if __name__ == "__main__":
    main()
