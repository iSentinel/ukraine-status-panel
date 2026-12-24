#!/usr/bin/env python3
"""Reconcile two historical .422 owner LCD sessions without release approval."""

import argparse
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.115.422-dev"
NOV9 = "2026-11-09"
NOV12 = "2026-11-12"


def safe_json_tool():
    """Reuse the strict, bounded, no-follow saved JSON reader."""
    path = ROOT / "tests/lcd-422-approval-boundary.py"
    spec = spec_from_file_location("usp422_historical_visual_reader", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require_owner_date(value, expected_date):
    """Require a zoned genuine dated observation, never sample time."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.date().isoformat() != expected_date:
        raise ValueError("Owner date or timezone inconsistent with session")


def historic_owner_gate(report):
    """Validate only the prior owner's actual no-flicker statement."""
    expected = {
        "status": "OWNER_REPORTED_NO_FLICKER_TELEMETRY_SEQUENCE_PASS",
        "device_version": VERSION,
        "owner_statement_original": "мерцаний не было",
        "owner_visual_observation": "NO_FLICKER_REPORTED",
        "owner_supplied_exact_press_timestamps": False,
        "owner_timestamped_event_markers_created": 0,
        "sample_count": 121,
        "sampled_page_indices": [0, 7, 1, 0],
        "late_confirmation_increments": 0,
        "rgb_hard_restart_attempt_increments": 0,
        "independent_optical_scanout_proven": False,
        "strict_owner_timed_marker_correlation_proven": False,
        "historic_415_release_promoted": False,
    }
    if any(report.get(k) != v for k, v in expected.items()):
        raise ValueError("Old owner observation was changed or overclaimed")
    if report.get("counter_anomalies") != []:
        raise ValueError("Old RGB counters require review")
    require_owner_date(report["recorded_at"], NOV9)


def modern_owner_gate(owner, association, owner_digest):
    """Keep current owner smoothness separate from prior no-flicker."""
    expected = {
        "status": "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL",
        "visual_experience_owner_confirmed_smooth": True,
        "actual_touch_times_provided": False,
        "explicit_flicker_or_black_frame_answer": "not_separately_stated",
        "human_timed_transition_markers_created": 0,
    }
    if any(owner.get(k) != v for k, v in expected.items()):
        raise ValueError("New owner evidence was changed or overclaimed")
    require_owner_date(owner["recorded_at_kyiv"], NOV12)
    if (association.get("status") !=
            "OWNER_SMOOTHNESS_CROSSBOUND_NOT_OPTICAL_RELEASE"
            or association.get("input_sha256", {}).get("owner") != owner_digest
            or association.get("trace_sha256") != owner.get("trace_sha256")
            or association.get("formal_release_approved") is not False
            or association.get("can_flash_ota") is not False
            or association.get("pixel_scanout_verified") is not False
            or association.get("timed_owner_markers_created") != 0
            or association.get("owner_exact_touch_times") != "NOT_SUPPLIED"
            or association.get("explicit_flicker_black_frame_result")
            != "NOT_SEPARATELY_STATED"):
        raise ValueError("New owner/RGB association is inconsistent")


def nested_evidence_gate(module, historic, paths):
    """Pin old trace and diagnostics without trusting embedded paths."""
    digests = {}
    snapshot = module.reader()
    for key, path in paths.items():
        evidence = historic.get("evidence", {}).get(key)
        if type(evidence) is not dict:
            raise ValueError("Missing historical saved evidence")
        expected_path = str(path.absolute().relative_to(ROOT))
        if evidence.get("path") != expected_path:
            raise ValueError("Historical evidence points to another path")
        payload = snapshot.read_source(path, maximum=524288)
        digest = sha256(payload).hexdigest()
        if digest != evidence.get("sha256"):
            raise ValueError("Historical evidence digest mismatch")
        if key == "trace":
            snapshot.validate_jsonl(payload)
        else:
            snapshot.check_json_depth(payload)
            value = json.loads(
                payload.decode("utf-8"),
                object_pairs_hook=snapshot.unique_object,
                parse_constant=snapshot.reject_constant,
                parse_float=snapshot.strict_float)
            if type(value) is not dict:
                raise ValueError("Historical diagnostic must be a JSON object")
        digests[key] = digest
    return digests


def reconcile(historic, owner, association, old_hash, new_hash, assoc_hash,
              nested):
    """Preserve observation scope; never auto-accept a release."""
    historic_owner_gate(historic)
    modern_owner_gate(owner, association, new_hash)
    if not all(nested.get(k) for k in ("trace", "timeline", "observability")):
        raise ValueError("Incomplete original visual evidence chain")
    return {
        "status": "TWO_OWNER_422_SESSIONS_VERIFIED_RELEASE_NO_GO",
        "firmware_version": VERSION,
        "old_session_day": NOV9,
        "old_owner_no_visible_flicker": "EXPLICITLY_REPORTED",
        "old_owner_words": historic["owner_statement_original"],
        "old_session_sampled_pages": historic["sampled_page_indices"],
        "old_session_exact_owner_press_times": "NOT_PROVIDED",
        "new_session_day": NOV12,
        "new_owner_smoothness": "EXPLICITLY_REPORTED",
        "new_session_separate_flicker_or_black_frame": "NOT_STATED",
        "new_session_exact_owner_press_times": "NOT_PROVIDED",
        "sources_sha256": {"old_owner": old_hash, "new_owner": new_hash,
                           "new_association": assoc_hash, **nested},
        "historical_optical_result_not_assumed_for_nov12": True,
        "independent_pixel_scanout_proven": False,
        "timed_owner_markers_invented": 0,
        "release_approved": False,
        "can_flash_ota": False,
        "device_contacted": False,
    }


def arguments():
    """Require source paths and independent prior report hashes."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("old-owner", "new-owner", "new-association",
                 "trace", "timeline", "observability"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("old-owner", "new-owner", "new-association"):
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main():
    """Read private snapshots and write one exclusive review, not an OTA."""
    args = arguments()
    module = safe_json_tool()
    snapshot = module.reader()
    old, old_hash = module.read_json(
        snapshot, args.old_owner, args.old_owner_sha256)
    new, new_hash = module.read_json(
        snapshot, args.new_owner, args.new_owner_sha256)
    assoc, assoc_hash = module.read_json(
        snapshot, args.new_association, args.new_association_sha256)
    paths = {"trace": args.trace, "timeline": args.timeline,
             "observability": args.observability}
    nested = nested_evidence_gate(module, old, paths)
    report = reconcile(old, new, assoc, old_hash, new_hash, assoc_hash, nested)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    logger.info("HISTORICAL_OWNER_422_VISUAL=PASS release_approved=False")


if __name__ == "__main__":
    main()
