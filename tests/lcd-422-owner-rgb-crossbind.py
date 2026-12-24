#!/usr/bin/env python3
"""Associate real owner smoothness with saved RGB evidence, without release."""

import argparse
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parent
VERSION = "0.115.422-dev"
EXPECTED_PAGES = ("Home", "Map fullscreen", "Weather", "Home")
EXPECTED_INDEXES = (0, 2, 1, 0)


def strict_reader():
    """Reuse the established bounded, no-follow JSON snapshot reader."""
    path = ROOT / "lcd-422-approval-boundary.py"
    spec = spec_from_file_location("usp422_owner_association_reader", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_owner(owner):
    """Require genuine smoothness feedback, not invented timed markers."""
    expected = {
        "status": "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL",
        "observed_user_input_received": True,
        "visual_experience_owner_confirmed_smooth": True,
        "actual_touch_times_provided": False,
        "sampled_transition_times_not_owner_touch_times": True,
        "human_timed_transition_markers_created": 0,
        "explicit_flicker_or_black_frame_answer": "not_separately_stated",
    }
    if any(owner.get(key) != value for key, value in expected.items()):
        raise ValueError("Owner report contradicts saved visual testimony")
    for field in ("reported_lag_during_transitions",
                  "reported_jitter_or_shaking_during_transitions",
                  "reported_lag_or_jitter_after_transitions"):
        if owner.get(field) is not False:
            raise ValueError("Owner did not confirm smooth switching")
    if owner.get("observed_sequence") != [
            "Home", "Map", "Weather", "Home"]:
        raise ValueError("Owner did not observe the required page sequence")
    if not owner.get("owner_original_words"):
        raise ValueError("Original owner feedback is missing")


def validate_session(session):
    """Check only sampled page events and RGB continuity."""
    if session.get("device_version") != VERSION:
        raise ValueError("RGB session belongs to another firmware")
    if session.get("owner_physically_present") is not True:
        raise ValueError("Owner presence is not documented")
    if (session.get("sample_count") != 121
            or session.get("sampled_page_index_changes") != 3
            or session.get("duration_seconds", 0) < 600):
        raise ValueError("RGB session is incomplete or lacks transitions")
    if (session.get("new_rgb_late_frame_confirmations") != 0
            or session.get("new_rgb_hard_restarts") != 0
            or session.get("counter_continuity") != "PASS"):
        raise ValueError("RGB diagnostic counters are not continuous")
    if session.get("sampled_indices_are_not_exact_touch_times") is not True:
        raise ValueError("Sampled timestamps were mislabeled as touch events")


def validate_sequence(owner, session):
    """Bind all sampled indices and labels without faking touch times."""
    rows = session.get("sampled_sequence")
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("Expected four recorded sampled page states")
    if rows != owner.get("sampled_transitions"):
        raise ValueError("Owner and RGB session sample lists disagree")
    previous = None
    for row, index, page in zip(rows, EXPECTED_INDEXES, EXPECTED_PAGES):
        if (type(row) is not dict
                or type(row.get("sampled_page_index")) not in (int, float)
                or row["sampled_page_index"] != index
                or row.get("interpretation") != page
                or row.get("is_owner_event_timestamp") is not False):
            raise ValueError("Invalid sampled page transition attribution")
        try:
            timestamp = datetime.fromisoformat(row["sample_time_kyiv"])
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError("Invalid sampled time") from exc
        if (timestamp.tzinfo is None
                or (previous is not None and timestamp <= previous)):
            raise ValueError("Sampled timestamps are not ordered")
        previous = timestamp
    if (session.get("owner_exact_transition_times_received") is not False
            or session.get("owner_visual_marker_files_created") != 0):
        raise ValueError("Session claims nonexistent human timing markers")


def validate_readiness(owner, session, readiness, session_sha):
    """Require identical source and keep the formal release NO_GO."""
    digest = owner.get("trace_sha256")
    if (owner.get("source_report_sha256") != session_sha
            or digest != session.get("trace_sha256")
            or digest != readiness.get("source_sha256")):
        raise ValueError("Owner/RGB/readiness provenance is inconsistent")
    observations = readiness.get("observations", {})
    if (readiness.get("expected_version") != VERSION
            or observations.get("sample_count") != 121
            or observations.get("sampled_page_changes") != 3
            or observations.get("late_rgb_increments") != 0
            or observations.get("hard_restart_increments") != 0):
        raise ValueError("Saved RGB readiness differs from session facts")
    if (readiness.get("can_accept_firmware") is not False
            or readiness.get("can_release_firmware") is not False
            or readiness.get("flicker_absence_proven") is not False):
        raise ValueError("Owner smoothness cannot grant release acceptance")


def associate(owner, session, readiness, hashes):
    """Produce an advisory association, not optical or OTA acceptance."""
    validate_owner(owner)
    validate_session(session)
    validate_sequence(owner, session)
    validate_readiness(owner, session, readiness, hashes["session"])
    return {
        "status": "OWNER_SMOOTHNESS_CROSSBOUND_NOT_OPTICAL_RELEASE",
        "firmware_version": VERSION, "input_sha256": hashes,
        "trace_sha256": owner["trace_sha256"],
        "sampled_sequence": session["sampled_sequence"],
        "owner_reported_smooth_switching": True,
        "three_sampled_page_changes": True,
        "owner_exact_touch_times": "NOT_SUPPLIED",
        "explicit_flicker_black_frame_result": "NOT_SEPARATELY_STATED",
        "pixel_scanout_verified": False,
        "timed_owner_markers_created": 0,
        "formal_release_approved": False,
        "can_flash_ota": False, "device_contacted": False,
    }


def main():
    """Verify prior SHA256 values and write an immutable private report."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("owner", "session", "readiness"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reader = strict_reader()
    inputs = {}
    hashes = {}
    for name in ("owner", "session", "readiness"):
        inputs[name], hashes[name] = reader.read_json(
            reader.reader(), getattr(args, name),
            getattr(args, name + "_sha256"))
    report = associate(inputs["owner"], inputs["session"],
                       inputs["readiness"], hashes)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("OWNER_RGB_CROSSBIND=PASS can_release=False")


if __name__ == "__main__":
    main()
