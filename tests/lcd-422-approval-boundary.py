#!/usr/bin/env python3
"""Review .422 owner evidence without approving any firmware release."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
TARGET = "0.115.422-dev"


def reader():
    """Use the existing no-follow, bounded snapshot input reader."""
    path = ROOT / "tests/lcd-session-compare.py"
    spec = spec_from_file_location("usp_bound_owner_review_reader", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(module, path, expected=None):
    """Read one strict snapshot and enforce its prior hash if supplied."""
    data = module.read_source(path, maximum=65536)
    module.check_json_depth(data)
    digest = sha256(data).hexdigest()
    if expected is not None:
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            raise ValueError("Malformed prior SHA256")
        if digest != expected:
            raise ValueError("Saved evidence does not match prior SHA256")
    try:
        value = json.loads(
            data.decode("utf-8"), object_pairs_hook=module.unique_object,
            parse_constant=module.reject_constant,
            parse_float=module.strict_float)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid saved JSON object") from exc
    if type(value) is not dict:
        raise ValueError("Saved release input must be a JSON object")
    return value, digest


def require_valid_evidence(owner, readiness, power):
    """Refuse mismatched or forged input claims before writing a review."""
    if owner.get("status") != (
            "OWNER_POSITIVE_VISUAL_OBSERVATION_NOT_RELEASE_APPROVAL"):
        raise ValueError("Not an authentic saved smoothness observation")
    if (owner.get("observed_user_input_received") is not True
            or owner.get("visual_experience_owner_confirmed_smooth")
            is not True):
        raise ValueError("Owner smoothness evidence not recorded")
    if owner.get("trace_sha256") != readiness.get("source_sha256"):
        raise ValueError("Owner report and RGB trace differ")
    if readiness.get("expected_version") != TARGET:
        raise ValueError("LCD readiness belongs to the wrong firmware")
    if (readiness.get("can_accept_firmware") is not False
            or readiness.get("can_release_firmware") is not False):
        raise ValueError("Cannot replace an authorized release decision")
    if (type(power.get("voltages")) is not list
            or len(power["voltages"]) < 3
            or any(type(v) not in (float, int)
                   for v in power["voltages"])):
        raise ValueError("Mains evidence is missing valid samples")


def blockers(policy, approval, owner, readiness, power):
    """Identify unresolved release gates without promoting the target."""
    missing = []
    if policy.get("supported_release") != TARGET:
        missing.append("approval_policy_targets_other_version")
    if (approval.get("release_version") != TARGET
            or approval.get("decision") != "APPROVE_RECEIPT_V2_PROMOTION"):
        missing.append("owner_receipt_not_for_422")
    if owner.get("actual_touch_times_provided") is not True:
        missing.append("exact_owner_transition_times_not_supplied")
    if owner.get("explicit_flicker_or_black_frame_answer") == (
            "not_separately_stated"):
        missing.append("separate_flicker_black_frame_report_missing")
    if readiness["gates"].get("human_page_transition_correlation") != "PASS":
        missing.append("human_timed_transition_correlation_missing")
    if readiness.get("physical_scanout_proven") is not True:
        missing.append("physical_frame_scanout_not_independently_proven")
    if power.get("status") != "GO_NORMAL_VOLTAGE_OBSERVED":
        missing.append("current_voltage_preflight_not_go")
    missing.append("explicit_422_release_owner_approval_and_proofs_pending")
    return missing


def evaluate(policy, approval, owner, readiness, power, hashes):
    """Return advisory status; no version or content can enable apply."""
    require_valid_evidence(owner, readiness, power)
    return {
        "status": "NO_GO_OWNER_422_RELEASE_REVIEW_ONLY",
        "review_target": TARGET,
        "installed_identity_claim": TARGET,
        "owner_visual_smoothness": "PASS_OWNER_REPORTED",
        "flicker_separately_confirmed": False,
        "owner_exact_touch_timestamps": bool(
            owner.get("actual_touch_times_provided") is True),
        "rgb_trace_sha256": owner["trace_sha256"],
        "sampled_uart_status": readiness["gates"].get(
            "uart_ready_timing_for_422"),
        "power_status": power["status"],
        "power_voltages_v": power["voltages"],
        "policy_target": policy.get("supported_release"),
        "existing_owner_receipt_target": approval.get("release_version"),
        "sources_sha256": hashes,
        "blockers": blockers(policy, approval, owner, readiness, power),
        "advisory_only": True,
        "can_apply_release": False,
        "can_flash_ota": False,
        "human_markers_synthesized": 0,
        "device_contacted": False,
    }


def arguments():
    """Require prior hashes for physical evidence and a new output file."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "approval", "owner", "readiness", "power"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("owner", "readiness", "power"):
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main():
    """Write one immutable advisory without connecting to the ESP32."""
    args = arguments()
    source = reader()
    data = {}
    hashes = {}
    for name in ("policy", "approval", "owner", "readiness", "power"):
        expected = getattr(args, name + "_sha256", None)
        data[name], hashes[name] = read_json(
            source, getattr(args, name), expected)
    result = evaluate(*(data[key] for key in (
        "policy", "approval", "owner", "readiness", "power")), hashes)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    logger.info("LCD_422_OWNER_RELEASE_BOUNDARY={} blockers={}",
                result["status"], result["blockers"])


if __name__ == "__main__":
    main()
