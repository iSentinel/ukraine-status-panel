#!/usr/bin/env python3
"""Check QR426 Map timing failures, rollover, bounds and privacy output."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from loguru import logger

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/qr426-map-transition-log-analyzer.py"


def module():
    """Import local analyzer without connecting to the panel."""
    spec = spec_from_file_location("qr426_map_log_native", SCRIPT)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def missing_or_broken(analyzer):
    """Treat missing markers, unmatched palette and long gaps as unknown."""
    empty = analyzer.summarize(("something unrelated", "secret password ABC"))
    assert empty["status"] == "NO_MAP_ENTRY_MARKERS_OPTICAL_UNVERIFIED"
    assert empty["map_entries"] == 0
    assert empty["timing_is_not_optical_acceptance"] is True
    unmatched = analyzer.summarize(("QR425_PALETTE_BEGIN ms=100",))
    assert unmatched["palette_transactions_incomplete"] == 1
    orphan = analyzer.summarize(("QR425_PALETTE_END ms=200 palette=1",))
    assert orphan["palette_transactions_incomplete"] == 1
    invalid = analyzer.summarize(("QR425_PALETTE_BEGIN ms=10",
                                   "QR425_PALETTE_END ms=90000 palette=1"))
    assert invalid["palette_transactions_incomplete"] == 1


def rollover_and_frame(analyzer):
    """Handle 32-bit millis overflow without reporting device stability."""
    assert analyzer.gap_ms(4294967290, 5) == 11
    r = analyzer.summarize(("QR425_MAP_ENTRY ms=4294967290 cached=1 target=2",
                            "QR425_PALETTE_BEGIN ms=4294967290",
                            "QR425_PALETTE_END ms=5 palette=2"))
    assert r["palette_duration_ms_max"] == 11
    assert r["palette_over_16ms_count"] == 0
    assert r["status"] == "TIMING_MARKERS_PRESENT_OPTICAL_UNVERIFIED"


def cli_privacy(analyzer):
    """Require safe aggregate-only local output and exclusive output path."""
    with TemporaryDirectory(prefix="qr426-log-test-") as tmp:
        directory = Path(tmp)
        raw = directory / "private.log"
        report = directory / "aggregate.json"
        raw.write_text("QR425_MAP_ENTRY ms=1 cached=0 target=0\n"
                       "PRIVATE_TOKEN_DO_NOT_ECHO\n")
        cmd = [sys.executable, str(SCRIPT), "--input", str(raw),
               "--output", str(report)]
        first = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=10, check=False)
        assert first.returncode == 0
        assert report.stat().st_mode & 0o777 == 0o600
        result = json.loads(report.read_text())
        assert "PRIVATE_TOKEN_DO_NOT_ECHO" not in report.read_text()
        assert result["map_entries"] == 1
        second = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=10, check=False)
        assert second.returncode != 0
        linked = directory / "linked.log"
        linked.symlink_to(raw)
        try:
            analyzer.run(linked)
        except ValueError:
            pass
        else:
            raise AssertionError("Symlink log was read")
        assert report.is_file()


def require_invalid(analyzer: ModuleType, path: Path) -> None:
    """Require rejection of an invalid local input without opening a device."""
    try:
        analyzer.run(path)
    except ValueError:
        return
    raise AssertionError("Invalid timing input accepted")


def marker_bounds(analyzer: ModuleType) -> None:
    """Check rollover range and account for a displaced palette begin."""
    result = analyzer.summarize(("QR425_PALETTE_BEGIN ms=1",
                                 "QR425_PALETTE_BEGIN ms=2",
                                 "QR425_PALETTE_END ms=8 palette=1"))
    if (result["palette_transactions_incomplete"] != 1
            or result["palette_transactions_completed"] != 1
            or result["palette_duration_ms_max"] != 6):
        raise AssertionError("Displaced palette begin not counted")
    for line in ("QR425_PALETTE_BEGIN ms=4294967296",
                 "QR425_MAP_ENTRY ms=1 cached=4294967296 target=0",
                 "QR425_PALETTE_END ms=1 palette=" + "9" * 100,
                 "Rendered frame revision=test changes=1 duration=4294967296 ms"):
        try:
            analyzer.parse_marker(line)
        except ValueError:
            continue
        raise AssertionError("Out-of-range timing marker accepted")


def snapshot_bounds(analyzer: ModuleType) -> None:
    """Reject nonregular, oversized and changing files before analysis."""
    with TemporaryDirectory() as folder:
        path = Path(folder) / "trace.log"
        os.mkfifo(path)
        require_invalid(analyzer, path)
        path.unlink()
        path.write_bytes(b"12345")
        with patch.object(analyzer, "MAX_INPUT_BYTES", 4):
            require_invalid(analyzer, path)
        before = path.stat()
        after = SimpleNamespace(st_size=before.st_size,
                                st_mode=before.st_mode,
                                st_mtime_ns=before.st_mtime_ns + 1,
                                st_ctime_ns=before.st_ctime_ns)
        with patch.object(os, "fstat", side_effect=(before, after)):
            require_invalid(analyzer, path)
        path.write_bytes(b"QR425_PALETTE_BEGIN ms=1\r\n"
                         b"QR425_PALETTE_END ms=3 palette=1\r")
        if analyzer.run(path)["palette_duration_ms_max"] != 2:
            raise AssertionError("Universal newline handling changed")
        path.write_bytes(b"")
        if analyzer.run(path)["map_entries"] != 0:
            raise AssertionError("Empty log contract changed")


def main():
    """Validate the deliberately fabricated input without any ESP32 contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    analyzer = module()
    missing_or_broken(analyzer)
    rollover_and_frame(analyzer)
    cli_privacy(analyzer)
    marker_bounds(analyzer)
    snapshot_bounds(analyzer)
    logger.info("QR426_MAP_LOG_BOUNDS=PASS marker_cases=5 snapshot_cases=5")
    logger.info("QR426_MAP_TRANSITION_LOG_NEGATIVE=PASS empty_orphan_rollover "
                "privacy_exclusive_output symlink_rejected")


if __name__ == "__main__":
    main()
