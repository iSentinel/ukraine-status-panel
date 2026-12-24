#!/usr/bin/env python3
"""Exercise future RGB counter timeline with strict negative fixtures."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/lcd-rgb-counter-timeline.py"


def load_model():
    """Load analyzer without contacting a device."""
    spec = spec_from_file_location("usp_rgb_counter_model", SCRIPT)
    model = module_from_spec(spec)
    spec.loader.exec_module(model)
    return model


def sample(late, restart, page, minute=0):
    """Build one authenticated-by-no-one synthetic task-side sample."""
    values = {
        "RGB Late Frame Confirmations": late,
        "RGB Hard Restart Attempts": restart,
        "LCD Logical Page Index": page,
    }
    return {
        "kind": "sample",
        "timestamp_utc": f"2026-11-08T02:{minute:02d}:00Z",
        "values": values,
        "age_s": {key: 3 for key in values},
    }


def assert_invalid(action):
    """Require malformed input to fail closed."""
    try:
        action()
    except (ValueError, TypeError):
        return
    raise AssertionError("Malformed RGB counter evidence accepted")


def model_cases(module):
    """Check healthy and anomalous transitions without visual claims."""
    meta = {"kind": "meta", "schema": 1,
            "source": "native_api_readonly", "version": "0.115.422-dev"}
    stable = module.analyze(meta, [sample(0, 0, 0), sample(0, 0, 3, 1)])
    assert stable["status"] == "COUNTERS_STABLE_NOT_VISUAL_ACCEPTANCE"
    assert stable["logical_page_changes"] == 1
    assert stable["can_accept_firmware"] is False
    late = module.analyze(meta, [sample(0, 0, 0), sample(2, 0, 2, 1)])
    assert late["late_confirmation_increments"] == 2
    assert late["status"] == "COUNTER_CHANGES_REVIEW"
    hard = module.analyze(meta, [sample(0, 0, 1), sample(0, 1, 1, 1)])
    assert hard["hard_restart_attempt_increments"] == 1
    reset = module.analyze(meta, [sample(2, 3, 0), sample(0, 0, 1, 1)])
    assert reset["status"] == "COUNTER_CONTINUITY_NO_GO"
    assert_invalid(lambda: module.analyze(
        meta, [sample(0, 0, 0, 1), sample(0, 0, 1, 0)]))
    assert_invalid(lambda: module.sample_values(
        dict(sample(0, 0, 1), values={"RGB Late Frame Confirmations": True})))
    assert_invalid(lambda: module.sample_values(
        dict(sample(0, 0, 1), age_s={"RGB Late Frame Confirmations": 50})))
    assert_invalid(lambda: module.parse_timestamp(
        dict(sample(0, 0, 1), timestamp_utc="2026-11-08T02:00:00")))
    return meta, 8


def cli_cases(model, meta):
    """Verify bounded complete JSONL and no-overwrite behavior."""
    with TemporaryDirectory(prefix="usp-rgb-timeline-") as folder:
        inp = Path(folder) / "data.jsonl"
        out = Path(folder) / "analysis.json"
        rows = [meta, sample(0, 0, 0), sample(1, 0, 1, 1),
                {"kind": "summary", "samples": 2, "read_only": True,
                 "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"}]
        inp.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
        args = [sys.executable, str(SCRIPT), "--input", str(inp),
                "--output", str(out)]
        proc = subprocess.run(args, capture_output=True,
                              text=True, timeout=10)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(out.read_text())[
            "status"] == "COUNTER_CHANGES_REVIEW"
        assert subprocess.run(args, capture_output=True,
                              timeout=10).returncode == 2
        rows[-1]["samples"] = 3
        inp.write_text("\n".join(json.dumps(row) for row in rows))
        assert_invalid(lambda: model.read_rows(inp))
    return 3


def page_transition_coverage_cases(module):
    """Distinguish absent page switches from sampled transitions."""
    meta = {"kind": "meta", "schema": 1,
            "source": "native_api_readonly", "version": "synthetic"}
    quiet = module.analyze(
        meta, [sample(0, 0, 0), sample(0, 0, 0, 1)])
    assert quiet["page_transition_coverage"] == "NO_OBSERVED_PAGE_SWITCH"
    assert quiet["sampled_page_transition_events"] == []
    assert quiet["flicker_absence_proven"] is False
    changed = module.analyze(
        meta, [sample(0, 0, 0), sample(2, 1, 3, 1)])
    assert changed["page_transition_coverage"] == "OBSERVED_IN_SAMPLED_STATES"
    assert changed["logical_page_changes"] == 1
    event = changed["sampled_page_transition_events"][0]
    assert event["from_page_index"] == 0
    assert event["to_page_index"] == 3
    assert event["late_delta_since_previous_sample"] == 2
    assert event["restart_delta_since_previous_sample"] == 1
    assert event["sampling_cannot_detect_intermediate_pages"] is True
    assert event["observed_at_utc"].endswith("+00:00")
    assert changed["physical_frame_completion_proven"] is False
    return 4


def valid_trace(path):
    """Write one completed synthetic RGB trace for source integrity QA."""
    meta = {"kind": "meta", "schema": 1, "source": "native_api_readonly",
            "version": "0.115.422-dev", "native_identity_checked": True,
            "read_only": True}
    footer = {"kind": "summary", "samples": 2, "read_only": True,
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"}
    rows = (meta, sample(0, 0, 0), sample(0, 0, 1, 1), footer)
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def bad_json_sources(model, root, valid):
    """Reject nonfinite ignored fields, duplicate keys and invalid UTF8."""
    lines = valid.read_text().splitlines()
    additions = (
        ("nan", ',"extra":NaN}'),
        ("infinity", ',"extra":Infinity}'),
        ("float-overflow", ',"extra":1e999}'),
        ("duplicate-version", ',"version":"0.115.422-dev"}'),
        ("nested-duplicate", ',"extra":{"a":1,"a":2}}'),
        ("excessive-nesting", ',"extra":' + "[" * 75 +
         "0" + "]" * 75 + "}"),
    )
    count = 0
    for name, change in additions:
        changed = root / (name + ".jsonl")
        altered = list(lines)
        altered[0] = altered[0][:-1] + change
        changed.write_text("\n".join(altered) + "\n")
        assert_invalid(lambda: model.inspect(changed))
        count += 1
    invalid = root / "invalid-utf8.jsonl"
    invalid.write_bytes(b"\xff" + b" " * 100)
    assert_invalid(lambda: model.inspect(invalid))
    return count + 1


def unsafe_input_paths(model, root, valid):
    """Reject linked parents, linked files, traversal and FIFO evidence."""
    link = root / "linked-file"
    link.symlink_to(valid)
    parent = root / "linked-parent"
    parent.symlink_to(root, target_is_directory=True)
    fifo = root / "fifo"
    os.mkfifo(fifo)
    sub = root / "sub"
    sub.mkdir()
    huge = root / "oversize.jsonl"
    huge.write_bytes(b" " * (model.MAX_BYTES + 1))
    cases = (link, parent / valid.name, fifo, root,
             sub / ".." / valid.name, huge)
    for path in cases:
        assert_invalid(lambda source=path: model.inspect(source))
    return len(cases)


def snapshot_digest_case(model, root, valid):
    """Preserve source SHA if original pathname is replaced after parsing."""
    original = valid.read_bytes()
    original_analyze = model.analyze
    touched = [False]

    def replace_after_snapshot(*args):
        valid.write_bytes(b"REPLACED_AFTER_VALIDATION")
        touched[0] = True
        return original_analyze(*args)

    model.analyze = replace_after_snapshot
    try:
        report = model.inspect(valid)
    finally:
        model.analyze = original_analyze
        valid.write_bytes(original)
    assert touched[0]
    assert report["input_sha256"] == hashlib.sha256(original).hexdigest()
    assert report["can_accept_firmware"] is False
    return 1


def strict_source_integrity_cases(model):
    """Check one valid source plus adversarial saved-file behavior."""
    with TemporaryDirectory(prefix="usp-rgb-timeline-source-") as folder:
        root = Path(folder)
        valid = root / "valid.jsonl"
        valid_trace(valid)
        report = model.inspect(valid)
        assert report["input_sha256"] == hashlib.sha256(
            valid.read_bytes()).hexdigest()
        count = 1 + bad_json_sources(model, root, valid)
        count += unsafe_input_paths(model, root, valid)
        count += snapshot_digest_case(model, root, valid)
    return count


def precision_cases(model: ModuleType) -> None:
    """Prove sparse and precision-limited counters cannot appear stable."""
    check = TestCase()
    meta = {"kind": "meta", "schema": 1, "source": "native_api_readonly",
            "version": "0.115.422-dev"}
    for rows in ([sample(0, 0, 0)],
                 [sample(2**24, 0, 0), sample(2**24, 0, 1, 1)],
                 [sample(0, 2**24, 0), sample(0, 2**24, 0, 1)]):
        result = model.analyze(meta, rows)
        check.assertEqual(result["status"], "COUNTER_CONTINUITY_NO_GO")
    safe = model.analyze(meta, [sample(2**24-1, 0, 0),
                                sample(2**24-1, 0, 0, 1)])
    check.assertEqual(safe["status"], "COUNTERS_STABLE_NOT_VISUAL_ACCEPTANCE")
    footer = {"kind": "summary", "samples": 1, "read_only": True,
              "status": "CAPTURED_NOT_VISUAL_ACCEPTANCE"}
    for changed in (dict(meta, schema=True), dict(meta, schema=1.0),
                    dict(meta, read_only=False)):
        raw = "\n".join(json.dumps(row)
                          for row in (changed, sample(0, 0, 0), footer))
        assert_invalid(lambda: model.parse_bytes(raw.encode()))
    assert_invalid(lambda: model.number(10**1000, 4294967295))
    logger.info("LCD_RGB_COUNTER_PRECISION_NATIVE=PASS cases=8")


def main():
    """Run synthetic-only host fixtures and reject false acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    model = load_model()
    meta, basic = model_cases(model)
    total = basic + cli_cases(model, meta)
    total += page_transition_coverage_cases(model)
    integrity = strict_source_integrity_cases(model)
    precision_cases(model)
    logger.info("LCD_RGB_TIMELINE_SOURCE_INTEGRITY=PASS cases={} "
                "device_contacted=False", integrity)
    logger.info("LCD_RGB_COUNTER_TIMELINE_NATIVE=PASS cases={} "
                "no_hardware=True no_visual_claim=True", total)


if __name__ == "__main__":
    main()
