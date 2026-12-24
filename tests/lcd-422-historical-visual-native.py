#!/usr/bin/env python3
"""Synthetic two-session .422 visual provenance safety regression."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parent


def tool():
    """Import advisory validation functions without running CLI I/O."""
    spec = spec_from_file_location(
        "usp422historicalvisualnative", ROOT / "lcd-422-historical-visual-review.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixtures():
    """Return two intentionally distinct genuine-looking synthetic reports."""
    historic = {
        "status": "OWNER_REPORTED_NO_FLICKER_TELEMETRY_SEQUENCE_PASS",
        "device_version": "0.115.422-dev",
        "owner_statement_original": "мерцаний не было",
        "owner_visual_observation": "NO_FLICKER_REPORTED",
        "recorded_at": "2026-11-09T11:26:52+02:00",
        "owner_supplied_exact_press_timestamps": False,
        "owner_timestamped_event_markers_created": 0,
        "sample_count": 121, "sampled_page_indices": [0, 7, 1, 0],
        "late_confirmation_increments": 0,
        "rgb_hard_restart_attempt_increments": 0, "counter_anomalies": [],
        "independent_optical_scanout_proven": False,
        "strict_owner_timed_marker_correlation_proven": False,
        "historic_415_release_promoted": False, "evidence": {},
    }
    recent = {
        "status": "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL",
        "visual_experience_owner_confirmed_smooth": True,
        "actual_touch_times_provided": False,
        "explicit_flicker_or_black_frame_answer": "not_separately_stated",
        "human_timed_transition_markers_created": 0,
        "recorded_at_kyiv": "2026-11-12T13:59:39+02:00",
        "trace_sha256": "a" * 64,
    }
    association = {
        "status": "OWNER_SMOOTHNESS_CROSSBOUND_NOT_OPTICAL_RELEASE",
        "input_sha256": {"owner": "b" * 64},
        "trace_sha256": "a" * 64,
        "formal_release_approved": False, "can_flash_ota": False,
        "pixel_scanout_verified": False, "timed_owner_markers_created": 0,
        "owner_exact_touch_times": "NOT_SUPPLIED",
        "explicit_flicker_black_frame_result": "NOT_SEPARATELY_STATED",
    }
    return historic, recent, association


def reject(call):
    """Require an invalid provenance or false release claim to fail."""
    try:
        call()
    except (ValueError, UnicodeError, json.JSONDecodeError):
        return 1
    raise AssertionError("Forged historical visual evidence accepted")


def semantic_cases(module):
    """Exercise positive association and old/modern independent claims."""
    old, recent, assoc = fixtures()
    nested = {"trace": "c" * 64, "timeline": "d" * 64,
              "observability": "e" * 64}
    passed = module.reconcile(old, recent, assoc, "f" * 64,
                              "b" * 64, "1" * 64, nested)
    assert passed["status"] == "TWO_OWNER_422_SESSIONS_VERIFIED_RELEASE_NO_GO"
    assert passed["old_owner_no_visible_flicker"] == "EXPLICITLY_REPORTED"
    assert passed["new_session_separate_flicker_or_black_frame"] == "NOT_STATED"
    assert passed["release_approved"] is False
    return 1


def forged_cases(module):
    """Refuse mismatched version, date, report words or release escalation."""
    cases = [
        (0, "device_version", "0.115.415-dev"),
        (0, "owner_statement_original", "мерцание было"),
        (0, "recorded_at", "2026-11-12T11:26:52+02:00"),
        (0, "recorded_at", "2026-11-09T11:26:52"),
        (0, "sampled_page_indices", [0, 2, 1, 0]),
        (0, "late_confirmation_increments", 1),
        (0, "historic_415_release_promoted", True),
        (1, "status", "OWNER_RELEASE_APPROVED"),
        (1, "recorded_at_kyiv", "2026-11-09T13:00:00+02:00"),
        (1, "explicit_flicker_or_black_frame_answer", "no_flicker_seen"),
        (1, "actual_touch_times_provided", True),
        (2, "formal_release_approved", True),
        (2, "can_flash_ota", True),
        (2, "pixel_scanout_verified", True),
        (2, "owner_exact_touch_times", "PROVEN"),
        (2, "timed_owner_markers_created", 3),
        (2, "trace_sha256", "f" * 64),
    ]
    count = 0
    for index, field, changed in cases:
        data = list(deepcopy(fixtures()))
        data[index][field] = changed
        count += reject(lambda: module.reconcile(
            *data, "f" * 64, "b" * 64, "1" * 64,
            {"trace": "c" * 64, "timeline": "d" * 64,
             "observability": "e" * 64}))
    return count


def nested_fixtures(folder):
    """Create private local-only copied evidence with truthful path pins."""
    old, _, _ = fixtures()
    paths = {}
    for key, data in (
            ("trace", b'{"kind":"sample","value":1}\n'),
            ("timeline", b'{"status":"fine"}'),
            ("observability", b'{"status":"fine"}')):
        path = folder / (key + ".jsonl" if key == "trace" else key + ".json")
        path.write_bytes(data)
        paths[key] = path
        old["evidence"][key] = {
            "path": str(path.relative_to(folder)),
            "sha256": sha256(data).hexdigest(),
        }
    return old, paths


def source_cases(module):
    """Confirm single immutable snapshots reject forged or linked sources."""
    reader = module.safe_json_tool()
    with TemporaryDirectory(prefix="usp422-history-") as name:
        folder = Path(name)
        previous_root = module.ROOT
        module.ROOT = folder
        try:
            old, paths = nested_fixtures(folder)
            found = module.nested_evidence_gate(reader, old, paths)
            assert len(found) == 3
            count = 1
            corrupt = deepcopy(old)
            corrupt["evidence"]["timeline"]["sha256"] = "0" * 64
            count += reject(lambda: module.nested_evidence_gate(
                reader, corrupt, paths))
            link = folder / "linked.json"
            link.symlink_to(paths["timeline"])
            paths["timeline"] = link
            old["evidence"]["timeline"]["path"] = "linked.json"
            count += reject(lambda: module.nested_evidence_gate(
                reader, old, paths))
        finally:
            module.ROOT = previous_root
    return count


def main():
    """Run purely synthetic proof cases, without device or release changes."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = tool()
    total = semantic_cases(module)
    total += forged_cases(module)
    total += source_cases(module)
    logger.info("LCD_422_HISTORICAL_VISUAL_NATIVE=PASS cases={} "
                "release=False device_contacted=False", total)


if __name__ == "__main__":
    main()
