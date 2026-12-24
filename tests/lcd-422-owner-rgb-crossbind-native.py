#!/usr/bin/env python3
"""Synthetic owner/RGB .422 association safety checks, without device I/O."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parent
TIMES = ("13:40:46", "13:41:26", "13:41:56", "13:42:36")


def load():
    """Import the advisory tool without running the command-line path."""
    spec = spec_from_file_location(
        "usp422_owner_rgb_native", ROOT / "lcd-422-owner-rgb-crossbind.py")
    obj = module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def owner_fixture(rows, trace_hash):
    """Build synthetic direct owner observations without fake times."""
    return {
        "status": "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL",
        "observed_user_input_received": True,
        "visual_experience_owner_confirmed_smooth": True,
        "actual_touch_times_provided": False,
        "sampled_transition_times_not_owner_touch_times": True,
        "human_timed_transition_markers_created": 0,
        "explicit_flicker_or_black_frame_answer": "not_separately_stated",
        "reported_lag_during_transitions": False,
        "reported_jitter_or_shaking_during_transitions": False,
        "reported_lag_or_jitter_after_transitions": False,
        "observed_sequence": ["Home", "Map", "Weather", "Home"],
        "owner_original_words": "Smooth switching confirmed",
        "sampled_transitions": rows, "trace_sha256": trace_hash,
        "source_report_sha256": "b" * 64,
    }


def inputs():
    """Create distinct but mutually consistent synthetic saved records."""
    trace_hash = "a" * 64
    rows = [
        {"sample_time_kyiv": "2026-11-12T" + time + "+02:00",
         "sampled_page_index": page,
         "interpretation": label, "is_owner_event_timestamp": False}
        for time, page, label in zip(
            TIMES, (0, 2, 1, 0),
            ("Home", "Map fullscreen", "Weather", "Home"))
    ]
    session = {
        "device_version": "0.115.422-dev", "owner_physically_present": True,
        "sample_count": 121, "sampled_page_index_changes": 3,
        "duration_seconds": 600.001,
        "new_rgb_late_frame_confirmations": 0,
        "new_rgb_hard_restarts": 0, "counter_continuity": "PASS",
        "sampled_indices_are_not_exact_touch_times": True,
        "sampled_sequence": rows, "owner_exact_transition_times_received": False,
        "owner_visual_marker_files_created": 0, "trace_sha256": trace_hash,
    }
    owner = owner_fixture(rows, trace_hash)
    readiness = {
        "expected_version": "0.115.422-dev", "source_sha256": trace_hash,
        "observations": {"sample_count": 121, "sampled_page_changes": 3,
                         "late_rgb_increments": 0, "hard_restart_increments": 0},
        "can_accept_firmware": False, "can_release_firmware": False,
        "flicker_absence_proven": False,
    }
    return owner, session, readiness


def refusal(action):
    """Count one correctly rejected false proof."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Forged owner/session proof was accepted")


def positive_case(tool):
    """Show genuine smoothness can be associated but never promoted."""
    owner, session, readiness = inputs()
    report = tool.associate(
        owner, session, readiness, {"session": "b" * 64})
    assert report["owner_reported_smooth_switching"] is True
    assert report["three_sampled_page_changes"] is True
    assert not report["formal_release_approved"]
    assert not report["can_flash_ota"]
    assert report["explicit_flicker_black_frame_result"] == (
        "NOT_SEPARATELY_STATED")
    return 1


def semantic_cases(tool):
    """Reject wrong versions, fabricated pages, visual or time claims."""
    cases = [
        (0, "observed_user_input_received", False),
        (0, "visual_experience_owner_confirmed_smooth", False),
        (0, "explicit_flicker_or_black_frame_answer", "no_flicker_seen"),
        (0, "human_timed_transition_markers_created", 3),
        (0, "reported_jitter_or_shaking_during_transitions", True),
        (0, "source_report_sha256", "0" * 64),
        (0, "trace_sha256", "0" * 64),
        (1, "device_version", "0.115.415-dev"),
        (1, "sample_count", 10),
        (1, "sampled_page_index_changes", 2),
        (1, "new_rgb_hard_restarts", 1),
        (1, "owner_visual_marker_files_created", 3),
        (2, "expected_version", "0.115.415-dev"),
        (2, "can_release_firmware", True),
        (2, "flicker_absence_proven", True),
    ]
    total = 0
    for index, field, value in cases:
        data = list(deepcopy(inputs()))
        data[index][field] = value
        total += refusal(lambda: tool.associate(
            *data, {"session": "b" * 64}))
    return total


def page_cases(tool):
    """Refuse swapped page order, boolean indices and fake event times."""
    transforms = [
        lambda row: row.update(sampled_page_index=8),
        lambda row: row.update(sampled_page_index=False),
        lambda row: row.update(is_owner_event_timestamp=True),
        lambda row: row.update(sample_time_kyiv="2026-11-12T13:00:00+02:00"),
        lambda row: row.update(sample_time_kyiv="2026-11-12T13:41:26"),
    ]
    total = 0
    for action in transforms:
        owner, session, readiness = deepcopy(inputs())
        action(session["sampled_sequence"][1])
        owner["sampled_transitions"] = deepcopy(session["sampled_sequence"])
        total += refusal(lambda: tool.associate(
            owner, session, readiness, {"session": "b" * 64}))
    return total


def snapshot_cases(tool, folder):
    """Refuse swapped SHA, a linked file and duplicate saved JSON keys."""
    owner, _, _ = inputs()
    path = folder / "owner.json"
    path.write_text(json.dumps(owner))
    digest = sha256(path.read_bytes()).hexdigest()
    reader = tool.strict_reader()
    data, actual = reader.read_json(reader.reader(), path, digest)
    assert data == owner and actual == digest
    total = 1
    total += refusal(lambda: reader.read_json(
        reader.reader(), path, "f" * 64))
    link = folder / "linked.json"
    link.symlink_to(path)
    total += refusal(lambda: reader.read_json(
        reader.reader(), link, digest))
    path.write_text('{"status":1,"status":2}')
    digest = sha256(path.read_bytes()).hexdigest()
    total += refusal(lambda: reader.read_json(
        reader.reader(), path, digest))
    return total


def main():
    """Run all fixture checks and explicitly report no physical contact."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    tool = load()
    count = positive_case(tool) + semantic_cases(tool) + page_cases(tool)
    with TemporaryDirectory(prefix="usp-422-owner-crossbind-") as name:
        count += snapshot_cases(tool, Path(name))
    logger.info("LCD_422_OWNER_RGB_CROSSBIND_NATIVE=PASS cases={} "
                "device_contacted=False release_approved=False", count)


if __name__ == "__main__":
    main()
