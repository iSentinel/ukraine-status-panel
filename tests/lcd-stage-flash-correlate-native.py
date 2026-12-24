#!/usr/bin/env python3
"""Test synthetic gesture-to-LCD and flash correlation without panel access."""

import argparse
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lcd-stage-flash-correlate.py"
PHASES = ("gesture", "page_request", "page_loaded",
          "render_done", "submit", "hw_complete", "lvgl_ready")


def model():
    """Use the production-independent correlation script directly."""
    spec = importlib.util.spec_from_file_location("lcd_stage_flash", SCRIPT)
    source = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(source)
    return source, source.load_base()


def simulated(mode):
    """Create complete or intentionally corrupt synthetic frame sequences."""
    events = list(PHASES)
    if mode == "early":
        events[-2:] = ("lvgl_ready", "hw_complete")
    if mode == "overlap":
        events[5:5] = ("flash_begin", "flash_end")
    elif mode == "normal":
        events[3:3] = ("flash_begin", "flash_end")
    elif mode == "loss":
        events.pop()
    start = datetime(2026, 11, 18, tzinfo=timezone.utc)
    rows = []
    for index, name in enumerate(events):
        row = {
            "kind": "event", "chain_id": 42, "frame_id": 9,
            "event": name,
            "timestamp_utc": (
                start + timedelta(milliseconds=index * 20)
            ).isoformat(),
        }
        if name.startswith("flash_"):
            row["operation"] = "nvs_commit"
        rows.append(row)
    return rows


def fixture(mode):
    """Keep the trace explicitly fictional and not authenticatable."""
    events = simulated(mode)
    lost = 1 if mode == "loss" else 0
    meta = {"kind": "meta", "schema": 2,
            "source": "synthetic_host", "read_only": True}
    footer = {"kind": "summary", "events": len(events),
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
              "read_only": True, "dropped_events": lost,
              "capture_complete": not lost}
    return meta, events, footer


def case(source, base, mode):
    """Correlate real parser results and distinguish every status."""
    meta, events, footer = fixture(mode)
    stamps = base.aligned_timeline(events)
    result = source.analyze(meta, events, footer, stamps, base)
    assert result["may_accept_firmware"] is False
    assert result["authenticated_device_trace"] is False
    assert result["physical_flicker_fixed"] is False
    assert result["chains"]["42"]["frame_ids"] == [9]
    expected = {
        "normal": "HOST_ANALYSIS_ONLY",
        "early": "ANOMALIES_REVIEW",
        "overlap": "ANOMALIES_REVIEW",
        "loss": "INCOMPLETE_CAPTURE",
    }
    assert result["status"] == expected[mode], (mode, result)
    if mode == "early":
        assert "stage_order_violation" in result["anomalies"]
    if mode == "overlap":
        assert "flash_dma_overlap" in result["anomalies"]
    if mode == "loss":
        assert "capture_event_loss" in result["anomalies"]
    if mode == "normal":
        chain = result["chains"]["42"]
        assert len(chain["flash_ms"]) == 1
        assert chain["durations_ms"]["submit_to_hw_complete"] == 20
    return result


def reject(action):
    """Demand invalid evidence causes an exception, not false acceptance."""
    try:
        action()
    except (ValueError, TypeError, KeyError):
        return
    raise AssertionError("Invalid LCD evidence was accepted")


def flash_faults(source, base):
    """Track mismatched and nested operations without false overlap claims."""
    meta, events, footer = fixture("normal")
    wrong = [dict(row) for row in events]
    end = next(row for row in wrong if row["event"] == "flash_end")
    end["operation"] = "other_flash"
    result = source.analyze(
        meta, wrong, footer, base.aligned_timeline(wrong), base)
    assert "unpaired_flash_end" in result["anomalies"]
    assert "unclosed_flash" in result["anomalies"]
    assert result["chains"]["42"]["flash_ms"] == []
    assert not result["chains"]["42"]["flash_dma_overlap"]
    mixed = [dict(row) for row in events]
    mixed[0]["frame_id"] = 10
    result = source.analyze(
        meta, mixed, footer, base.aligned_timeline(mixed), base)
    assert "cross_frame_chain" in result["anomalies"]
    marker = {
        "kind": "human_visual_flicker_marker",
        "source": "human_manual",
        "flicker_observed": True,
        "timestamp_utc": events[-1]["timestamp_utc"],
    }
    result = source.analyze(
        meta, events, footer, base.aligned_timeline(events), base, marker)
    assert result["human_event"]["status"] == "CORRELATED_TIME_WINDOW"
    assert result["human_event"]["nearby_total"] == len(events)
    assert result["physical_flicker_fixed"] is False
    return 3



def distribution_test(source, base):
    """Include all four measured frames and one explicitly incomplete frame."""
    start = datetime(2026, 11, 18, tzinfo=timezone.utc)
    frames = []
    delays = (10, 20, 30, 100)
    for frame_id, delay in enumerate(delays, 1):
        ticks = (0, 1, 2, 3, 4, 4 + delay, 5 + delay)
        for phase, offset in zip(PHASES, ticks):
            frames.append({
                "kind": "event", "chain_id": frame_id,
                "frame_id": frame_id, "event": phase,
                "timestamp_utc": (
                    start + timedelta(milliseconds=1000 * frame_id + offset)
                ).isoformat(),
            })
    for offset, phase in enumerate(PHASES[:5]):
        frames.append({
            "kind": "event", "chain_id": 5, "frame_id": 5,
            "event": phase,
            "timestamp_utc": (
                start + timedelta(milliseconds=5000 + offset)
            ).isoformat(),
        })
    report = source.analyze(
        {"source": "synthetic_host"}, frames, {"dropped_events": 0},
        base.aligned_timeline(frames), base)
    measured = report["distribution"]
    assert report["status"] == "ANOMALIES_REVIEW"
    assert measured["chains_total"] == 5
    assert measured["chains_complete_ordered"] == 4
    assert measured["chains_incomplete_or_unordered"] == 1
    metrics = measured["metrics_ms"]["submit_to_hw_complete"]
    assert metrics == {
        "count": 4, "min": 10, "median": 25.0,
        "p95": 100, "max": 100,
    }, metrics
    assert source.metric_distribution(list(range(1, 21)))["p95"] == 19
    assert report["may_accept_firmware"] is False
    return 5



def malformed(source, base):
    """Reject malformed source, footer, timestamps, IDs and flash records."""
    with TemporaryDirectory(prefix="usp-lcd-stage-bad-") as folder:
        path = Path(folder) / "trace.jsonl"
        meta, events, footer = fixture("normal")
        broken = [
            (dict(meta, read_only=False), events, footer),
            (dict(meta, schema=1), events, footer),
            (meta, events, dict(footer, events=10)),
            (meta, events, dict(footer, capture_complete=False)),
            (meta, [dict(events[0], chain_id=True), *events[1:]], footer),
            (meta, [dict(events[0], frame_id=0), *events[1:]], footer),
            (meta, [dict(events[0], event="fake"), *events[1:]], footer),
            (meta, [dict(events[0], operation="nvs"), *events[1:]], footer),
        ]
        for record in broken:
            path.write_text("\n".join(json.dumps(x) for x in
                                      (record[0], *record[1], record[2])))
            reject(lambda: source.read_capture(path, base))
        path.write_text('{"kind":"meta","kind":"meta"}\n')
        reject(lambda: source.read_capture(path, base))
    return len(broken) + 1


def cli_test():
    """Exercise the CLI including no-overwrite behavior."""
    with TemporaryDirectory(prefix="usp-lcd-stage-cli-") as folder:
        root = Path(folder)
        trace, output = root / "input.jsonl", root / "report.json"
        meta, events, footer = fixture("normal")
        trace.write_text("\n".join(json.dumps(x) for x in
                                   (meta, *events, footer)) + "\n")
        cmd = [sys.executable, str(SCRIPT),
               "--trace", str(trace), "--output", str(output)]
        subprocess.run(cmd, check=True, capture_output=True,
                       text=True, timeout=30)
        report = json.loads(output.read_text())
        assert report["status"] == "HOST_ANALYSIS_ONLY"
        assert not report["may_accept_firmware"]
        duplicate = subprocess.run(cmd, capture_output=True,
                                   text=True, timeout=30)
        assert duplicate.returncode != 0
    return 2


def main():
    """Run four synthetic scenarios and strict parsing negatives."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source, base = model()
    for name in ("normal", "early", "overlap", "loss"):
        case(source, base, name)
    count = malformed(source, base)
    events = flash_faults(source, base)
    distributions = distribution_test(source, base)
    cli = cli_test()
    logger.info("LCD_STAGE_FLASH_NATIVE=PASS cases=4 malformed={} "
                "flash_and_visual={} distribution={} cli={} "
                "device_contacted=False ota=0",
                count, events, distributions, cli)


if __name__ == "__main__":
    main()
