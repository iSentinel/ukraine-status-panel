#!/usr/bin/env python3
"""Validate offline LCD frame correlation and fail-closed event parsing."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load_model():
    """Use the real local parser without connecting to the LCD."""
    p = ROOT / "scripts/lcd-frame-event-correlate.py"
    spec = spec_from_file_location("lcd_frame_correlate", p)
    model = module_from_spec(spec)
    spec.loader.exec_module(model)
    return model


def fixture():
    """Make explicitly fictional read-only frame event records."""
    meta = {"kind": "meta", "schema": 1,
            "source": "device_readonly", "read_only": True}
    events = [
        {"kind": "event", "frame_id": 1, "event": event,
         "timestamp_utc": f"2026-11-07T20:00:0{i}Z"}
        for i, event in enumerate(("submit", "hw_complete", "lvgl_ready"))]
    return meta, events


def expect_invalid(action):
    """Reject malformed evidence rather than treating it as a display pass."""
    try:
        action()
    except (ValueError, TypeError):
        return
    raise AssertionError("Invalid LCD evidence was accepted")


def analysis_cases(model):
    """Check separate hardware confirmation and LVGL ready semantics."""
    meta, events = fixture()
    clean = model.analyze(meta, events)
    assert clean["status"] == "HOST_ANALYSIS_ONLY"
    assert clean["counts"]["hardware_confirmed"] == 1
    assert clean["counts"]["lvgl_ready"] == 1
    assert not clean["may_accept_firmware"]
    issues = events[:1] + events[2:]
    bad = model.analyze(meta, issues)
    assert "unconfirmed_ready" in bad["anomalies"]
    assert bad["counts"]["hardware_confirmed"] == 0
    duplicate = model.analyze(meta, events + [events[-1]])
    assert "duplicate_ready" in duplicate["anomalies"]
    orphan = model.analyze(meta, events[1:])
    assert "orphan_events" in orphan["anomalies"]
    restart = model.analyze(meta, [events[0], dict(
        events[1], event="rgb_restart"), events[-1]])
    assert "unconfirmed_ready" in restart["anomalies"]
    assert restart["counts"]["restarts"] == 1
    other = dict(events[0], frame_id=2)
    overlap = model.analyze(meta, [events[0], other, events[1], events[2]])
    assert "overlapping_submits" in overlap["anomalies"]
    after_ready = model.analyze(meta, events + [dict(
        events[2], event="rgb_restart")])
    assert "restart_after_ready" in after_ready["anomalies"]
    return 7


def marker_cases(model):
    """Correlate time windows without creating visual acceptance."""
    meta, events = fixture()
    marker = {"kind": "human_visual_flicker_marker",
              "source": "human_manual", "flicker_observed": True,
              "timestamp_utc": "2026-11-07T20:00:02+00:00"}
    near = model.analyze(meta, events, marker, 10)["human_event"]
    assert near["status"] == "CORRELATED_TIME_WINDOW"
    assert near["nearby_total"] == 3
    marker["timestamp_utc"] = "2026-11-07T21:00:02+00:00"
    far = model.analyze(meta, events, marker, 10)["human_event"]
    assert far["status"] == "NO_NEARBY_EVENTS"
    marker["flicker_observed"] = False
    expect_invalid(lambda: model.analyze(meta, events, marker))
    return 3


def malformed_cases(model):
    """Reject invalid timestamps, frame IDs, JSON keys and missing metadata."""
    meta, events = fixture()
    footer = {"kind": "summary",
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
              "read_only": True, "events": 3,
              "dropped_events": 0, "capture_complete": True}
    with TemporaryDirectory(prefix="usp-lcd-frame-") as temp:
        file = Path(temp) / "trace.jsonl"
        file.write_text("\n".join(json.dumps(x) for x in
                                   (meta, *events, footer)))
        assert len(model.read_events(file)[1]) == 3
        wrong = dict(events[0], frame_id=True)
        file.write_text("\n".join(json.dumps(x) for x in
                                   (meta, wrong, dict(footer, events=1))))
        expect_invalid(lambda: model.read_events(file))
        file.write_text("\n".join(json.dumps(x) for x in (meta, *events)))
        expect_invalid(lambda: model.read_events(file))
        file.write_text("\n".join(json.dumps(x) for x in
                                   (meta, *events, dict(footer, events=2))))
        expect_invalid(lambda: model.read_events(file))
        file.write_text("\n".join(json.dumps(x) for x in
                                   (meta, *events, dict(footer, read_only=False))))
        expect_invalid(lambda: model.read_events(file))
        file.write_text('{"kind":"meta","kind":"meta"}\n')
        expect_invalid(lambda: model.read_events(file))
        file.write_text('{"kind":"meta","schema":NaN}\n')
        expect_invalid(lambda: model.read_events(file))
    ambiguous = [dict(events[0], timestamp_utc="2026-11-07T20:00:00")]
    expect_invalid(lambda: model.aligned_timeline(ambiguous))
    reversed_events = [events[2], events[0]]
    expect_invalid(lambda: model.aligned_timeline(reversed_events))
    return 8


def loss_cases(model):
    """Reject contradictory footers and diagnose dropped frame events."""
    meta, events = fixture()
    footer = {"kind": "summary", "events": 3, "read_only": True,
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
              "dropped_events": 0, "capture_complete": True}
    valid = model.analyze(meta, events, footer=footer)
    assert valid["status"] == "HOST_ANALYSIS_ONLY"
    assert valid["dropped_events"] == 0
    with TemporaryDirectory(prefix="usp-lcd-loss-") as folder:
        path = Path(folder) / "trace.jsonl"

        def load(candidate):
            """Write one synthetic report and run the real parser."""
            path.write_text("\n".join(json.dumps(x) for x in
                                      (meta, *events, candidate)))
            return model.read_events(path)

        for bad in (
                dict(footer, dropped_events=None),
                dict(footer, dropped_events=True),
                dict(footer, dropped_events=-1),
                dict(footer, dropped_events=4294967296),
                dict(footer, capture_complete=False),
                dict(footer, dropped_events=2),
                {k: v for k, v in footer.items() if k != "dropped_events"},
                {k: v for k, v in footer.items() if k != "capture_complete"}):
            expect_invalid(lambda candidate=bad: load(candidate))
        result = load(dict(footer, dropped_events=2,
                           capture_complete=False))
    partial = model.analyze(result[0], result[1], footer=result[2])
    assert partial["status"] == "INCOMPLETE_CAPTURE"
    assert "capture_event_loss" in partial["anomalies"]
    assert partial["dropped_events"] == 2
    assert partial["may_accept_firmware"] is False
    return 9


def cli_cases():
    """Exercise actual CLI success and exclusive report output."""
    meta, events = fixture()
    footer = {"kind": "summary", "events": 3, "read_only": True,
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE",
              "dropped_events": 0, "capture_complete": True}
    with TemporaryDirectory(prefix="usp-lcd-cli-") as folder:
        trace = Path(folder) / "trace.jsonl"
        output = Path(folder) / "analysis.json"
        trace.write_text("\n".join(json.dumps(row)
                                   for row in (meta, *events, footer)))
        command = [sys.executable, str(ROOT / "scripts/"
                   "lcd-frame-event-correlate.py"),
                   "--trace", str(trace), "--output", str(output)]
        result = subprocess.run(command, capture_output=True,
                                text=True, check=False, timeout=20)
        assert result.returncode == 0, result.stderr
        report = json.loads(output.read_text())
        assert report["event_count"] == 3
        assert report["status"] == "HOST_ANALYSIS_ONLY"
        assert report["capture_integrity"] == "DECLARED_NO_LOSS_UNVERIFIED"
        assert report["dropped_events"] == 0
        assert report["may_accept_firmware"] is False
        again = subprocess.run(command, capture_output=True,
                               text=True, check=False, timeout=20)
        assert again.returncode != 0  # Cannot overwrite prior evidence.
    return 2


def main():
    """Run synthetic-only regression with no hardware or runtime actions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model = load_model()
    positive = analysis_cases(model)
    positive += marker_cases(model)
    negative = malformed_cases(model) + loss_cases(model)
    cli = cli_cases()
    logger.info("LCD_FRAME_EVENT_CORRELATE_NATIVE=PASS scenarios={} "
                "malformed_rejected={} cli={} physical_acceptance=False",
                positive, negative, cli)


if __name__ == "__main__":
    main()
