#!/usr/bin/env python3
"""Test .422 release boundary without devices, secrets or real approvals."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parent


def load_guard():
    """Load the advisory-only review rather than running its CLI."""
    spec = spec_from_file_location(
        "usp422releaseboundary", ROOT / "lcd-422-approval-boundary.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixtures():
    """Return synthetic saved records for negative release cases."""
    trace = "a" * 64
    policy = {"supported_release": "0.115.415-dev"}
    approval = {"release_version": "0.115.415-dev",
                "decision": "APPROVE_RECEIPT_V2_PROMOTION"}
    owner = {
        "status": "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL",
        "observed_user_input_received": True,
        "visual_experience_owner_confirmed_smooth": True,
        "trace_sha256": trace, "actual_touch_times_provided": False,
        "explicit_flicker_or_black_frame_answer": "not_separately_stated"}
    readiness = {
        "expected_version": "0.115.422-dev", "source_sha256": trace,
        "can_accept_firmware": False, "can_release_firmware": False,
        "physical_scanout_proven": False,
        "gates": {"human_page_transition_correlation": "MISSING",
                  "uart_ready_timing_for_422":
                  "SAMPLED_LVGL_READY_NOT_SCANOUT"}}
    power = {"status": "GO_NORMAL_VOLTAGE_OBSERVED",
             "voltages": [208.9, 209.2, 208.1]}
    return policy, approval, owner, readiness, power


def rejects(action):
    """Count safe refusal for forged or incomplete evidence."""
    try:
        action()
    except ValueError:
        return 1
    raise AssertionError("Unsafe saved release evidence was accepted")


def evaluate_cases(guard):
    """Keep .415 approvals from promoting installed .422."""
    policy, approval, owner, readiness, power = fixtures()
    report = guard.evaluate(
        policy, approval, owner, readiness, power, {})
    assert not report["can_apply_release"]
    assert report["status"] == "NO_GO_OWNER_422_RELEASE_REVIEW_ONLY"
    assert "approval_policy_targets_other_version" in report["blockers"]
    assert "owner_receipt_not_for_422" in report["blockers"]
    assert report["owner_visual_smoothness"] == "PASS_OWNER_REPORTED"
    count = 1
    revised_policy = {"supported_release": "0.115.422-dev"}
    revised_approval = deepcopy(approval)
    revised_approval["release_version"] = "0.115.422-dev"
    revised = guard.evaluate(
        revised_policy, revised_approval, owner, readiness, power, {})
    assert not revised["can_apply_release"]
    assert "explicit_422_release_owner_approval_and_proofs_pending" in (
        revised["blockers"])
    count += 1
    low = {"status": "NO_GO_LOW_VOLTAGE", "voltages": [203, 202.8, 203.1]}
    blocked = guard.evaluate(
        policy, approval, owner, readiness, low, {})
    assert "current_voltage_preflight_not_go" in blocked["blockers"]
    return count + 1


def forged_cases(guard):
    """Reject forged smoothness, mismatched traces or fake readiness."""
    policy, approval, owner, readiness, power = fixtures()
    cases = [
        ("owner", "status", "ACCEPTED"),
        ("owner", "observed_user_input_received", False),
        ("owner", "visual_experience_owner_confirmed_smooth", False),
        ("owner", "trace_sha256", "b" * 64),
        ("readiness", "expected_version", "0.115.415-dev"),
        ("readiness", "can_accept_firmware", True),
        ("readiness", "can_release_firmware", True),
        ("power", "voltages", []),
        ("power", "voltages", ["204", 204, 205]),
    ]
    count = 0
    for group, field, value in cases:
        copies = [deepcopy(x) for x in (
            policy, approval, owner, readiness, power)]
        slot = {"owner": 2, "readiness": 3, "power": 4}[group]
        copies[slot][field] = value
        count += rejects(lambda: guard.evaluate(*copies, {}))
    return count


def saved_input_cases(guard, folder):
    """Use strict bounded snapshots and reject modified or linked JSON."""
    data = {"status": "GO_NORMAL_VOLTAGE_OBSERVED",
            "voltages": [208, 209, 210]}
    path = folder / "good.json"
    path.write_text(json.dumps(data))
    digest = sha256(path.read_bytes()).hexdigest()
    reader = guard.reader()
    actual, found = guard.read_json(reader, path, digest)
    assert actual == data and found == digest
    count = 1
    count += rejects(
        lambda: guard.read_json(reader, path, "f" * 64))
    link = folder / "linked.json"
    link.symlink_to(path)
    count += rejects(
        lambda: guard.read_json(reader, link, digest))
    path.write_text('{"status":1,"status":2,"voltages":[1,2,3]}')
    digest = sha256(path.read_bytes()).hexdigest()
    count += rejects(
        lambda: guard.read_json(reader, path, digest))
    return count


def main():
    """Run synthetic approval-isolation checks and return a PASS count."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    guard = load_guard()
    total = evaluate_cases(guard) + forged_cases(guard)
    with TemporaryDirectory(prefix="usp422-approval-boundary-") as folder:
        total += saved_input_cases(guard, Path(folder))
    logger.info("LCD_422_APPROVAL_BOUNDARY_NATIVE=PASS cases={} "
                "release_applied=False uart_opened=False", total)


if __name__ == "__main__":
    main()
