#!/usr/bin/env python3
"""Test the future FreeRTOS ISR queue against the real LCD event analyzer."""

import argparse
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import shutil
import subprocess
from types import ModuleType
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests/lcd-frame-queue-correlation-native.cpp"
STAGE = ROOT / "tests/future"
STUBS = ROOT / "tests/fixtures/lcd_frame_static_queue/stubs"
MODEL = ROOT / "scripts/lcd-frame-event-correlate.py"
EVENT_NAMES = {1: "submit", 2: "hw_complete", 3: "lvgl_ready"}


def load_model() -> ModuleType:
    """Use the project's actual fail-closed correlation logic."""
    spec = importlib.util.spec_from_file_location("lcd_frame_model", MODEL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(binary: Path) -> None:
    """Compile a host-only queue fixture under ASan and UBSan."""
    cmd = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror", "-pthread",
        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
        "-fno-omit-frame-pointer", "-fno-pie", "-no-pie",
        "-I", str(STAGE), "-I", str(STUBS),
        str(SOURCE), "-o", str(binary),
    ]
    subprocess.run(cmd, check=True, timeout=80)


def decode(stdout: str) -> tuple[list, int]:
    """Reject any ambiguous, malformed or incomplete simulation output."""
    rows = stdout.strip().splitlines()
    if not rows or not rows[-1].startswith("lost,"):
        raise ValueError("Missing queue loss summary")
    if len(rows[-1].split(",")) != 2:
        raise ValueError("Ambiguous loss summary")
    dropped = int(rows[-1].split(",")[1])
    if dropped < 0 or dropped > 65535:
        raise ValueError("Invalid drop count")
    start = datetime(2026, 11, 18, tzinfo=timezone.utc)
    events = []
    for row in rows[:-1]:
        parts = row.split(",")
        if len(parts) != 4 or parts[0] != "event":
            raise ValueError("Invalid queue event format")
        frame, code, tick = map(int, parts[1:])
        if not 0 < frame <= 1000 or code not in EVENT_NAMES:
            raise ValueError("Invalid frame or event code")
        events.append({
            "kind": "event", "frame_id": frame,
            "event": EVENT_NAMES[code],
            "timestamp_utc": (
                start + timedelta(milliseconds=tick)
            ).isoformat(),
        })
    if not events:
        raise ValueError("Capture contains no frame events")
    return events, dropped


def negative_wire_cases() -> int:
    """Reject truncated, ambiguous or invalid simulated queue output."""
    corrupted = (
        "", "lost,0", "event,1,7,1\nlost,0",
        "event,0,1,1\nlost,0", "event,1,1,1\nlost,-1",
        "event,1,1,1\nlost,0\nlost,0",
        "event,1,1,broken\nlost,0",
    )
    for wire in corrupted:
        try:
            decode(wire)
        except (ValueError, TypeError):
            continue
        raise AssertionError("Corrupt queue record was accepted")
    return len(corrupted)


def verify(mode: str, result: dict) -> None:
    """Check exactly the distinct normal, early and loss outcomes."""
    assert result["may_accept_firmware"] is False
    assert result["physical_flicker_fixed"] is False
    assert result["actual_device_trace_authenticated"] is False
    if mode == "normal":
        assert result["status"] == "HOST_ANALYSIS_ONLY"
        assert result["counts"]["hardware_confirmed"] == 3
        assert result["counts"]["lvgl_ready"] == 3
        assert not result["anomalies"]
    elif mode == "early":
        assert result["status"] == "ANOMALIES_REVIEW"
        assert "unconfirmed_ready" in result["anomalies"]
        assert "duplicate_or_late_complete" in result["anomalies"]
    elif mode == "overflow":
        assert result["status"] == "INCOMPLETE_CAPTURE"
        assert result["dropped_events"] == 1
        assert "capture_event_loss" in result["anomalies"]
        assert result["counts"]["pending_without_ready"] == 1


def run_case(binary: Path, mode: str, model: ModuleType) -> None:
    """Run a simulated ISR producer and correlate its queued events."""
    result = subprocess.run(
        [str(binary), mode], check=True, capture_output=True,
        text=True, timeout=35,
    )
    events, dropped = decode(result.stdout)
    footer = {"kind": "summary", "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
              "events": len(events), "read_only": True,
              "dropped_events": dropped, "capture_complete": dropped == 0}
    meta = {"kind": "meta", "schema": 1, "read_only": True,
            "source": "synthetic_host_freertos_queue"}
    analysis = model.analyze(
        meta, events,
        footer=footer,
    )
    verify(mode, analysis)
    logger.info("R43308_QUEUE_CORRELATION={} PASS events={} drops={} "
                "status={} actual_device=False",
                mode, len(events), dropped, analysis["status"])


def main() -> None:
    """Never touch hardware, firmware, networking or an OTA endpoint."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    driver = ROOT / "components/mipi_rgb/mipi_rgb.cpp"
    if "usp_lcd_frame_static_queue.h" in driver.read_text():
        raise RuntimeError("Future diagnostic unexpectedly enabled")
    with TemporaryDirectory(prefix="usp-r43308-frame-pipeline-") as name:
        executable = Path(name) / "frame-queue"
        build(executable)
        model = load_model()
        for mode in ("normal", "early", "overflow"):
            run_case(executable, mode, model)
    malformed = negative_wire_cases()
    logger.info("R43308_QUEUE_CORRELATION_NATIVE=PASS cases=3 "
                "malformed_rejected={} hardware_acceptance=False ota=0",
                malformed)


if __name__ == "__main__":
    main()
