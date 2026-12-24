#!/usr/bin/env python3
"""Attest exact .447 preview bytes; never authorize firmware OTA."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/review433-pro3em-edge447-20261119"
HISTORIC = ROOT / "artifacts/build-cache-clean-20261118"
STATE = ROOT / ".work-state"
SOURCE = "firmware/ukraine-status-panel-pro3em-edge-preview-0.115.447-dev.yaml"
BUILD = "firmware/.esphome/.esphome/build/usp-pro3em-edge-preview-0-115-447/build"


def reject_nonfinite(value: str):
    """Never accept non-standard JSON NaN or infinity values."""
    raise ValueError(f"Non-finite JSON number: {value}")


def read_json(path: Path) -> dict:
    """Reject missing, linked, oversized, or malformed receipts."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 2**20:
        raise ValueError(f"Unsafe or missing receipt: {path}")
    value = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=reject_nonfinite,
    )
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def checked_sha(root: Path, relative: str, expected: str,
                size: int | None = None) -> str:
    """Compare bytes of a bounded repository file to its SHA256 pin."""
    path = root / relative
    if (Path(relative).is_absolute() or ".." in Path(relative).parts
            or not path.is_file() or path.is_symlink()):
        raise ValueError(f"Missing or unsafe input: {relative}")
    if (len(expected) != 64 or
            any(char not in "0123456789abcdef" for char in expected)):
        raise ValueError(f"Invalid SHA256 pin: {relative}")
    if size is not None and (type(size) is not int or path.stat().st_size != size):
        raise ValueError(f"Unexpected binary size: {relative}")
    actual = sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"SHA256 mismatch: {relative}")
    return actual


def verify_files(root: Path, record: dict) -> dict:
    """Bind the candidate, component, logs and all three exact images."""
    fixed = {
        SOURCE: record["source_sha256"],
        "components/usp_shelly_pro3em_edge/shelly_pro3em_client.cpp":
            record["edge_cpp_sha256"],
        "components/usp_shelly_pro3em_edge/pro3em_freshness.h":
            record["edge_header_sha256"],
        "artifacts/review433-pro3em-edge447-20261119/full-build.private.log":
            record["build_log_sha256"],
        "artifacts/review433-pro3em-edge447-20261119/targeted-regression.private.log":
            record["targeted_log_sha256"],
        ".work-state/active-firmware-release.json":
            record["active_manifest_sha256"],
        "artifacts/review433-pro3em-edge447-20261119/shelly-3ct63-post447-readonly.json":
            record["physical_rpc_evidence_sha256"],
        "artifacts/review433-pro3em-edge447-20261119/panel-installed-version-readonly.json":
            record["panel_identity_evidence_sha256"],
    }
    pinned = {name: checked_sha(root, name, digest)
              for name, digest in fixed.items()}
    for name in ("ota.bin", "factory.bin", "elf"):
        image = record["images"][name]
        expected_path = f"{BUILD}/firmware.{name}"
        if image["path"] != expected_path:
            raise ValueError(f"Image path not pinned: {name}")
        pinned[name] = checked_sha(
            root, expected_path, image["sha256"], image["bytes"])
    return pinned


def verify_metadata(record: dict, panel: dict, meter: dict) -> None:
    """Reject a stale, flashed, or physically unqualified preview."""
    if record["candidate_version"] != "0.115.447-dev":
        raise ValueError("Wrong candidate version")
    if record["status"] != "FULL_XTENSA_BUILD_18_NATIVE_PASS_RELEASE_NO_GO":
        raise ValueError("Candidate compile proof missing")
    if record["native_regression_passed"] != 18:
        raise ValueError("Native regression is incomplete")
    if record["edge_transition_native_checks"] != 9:
        raise ValueError("Freshness edge coverage incomplete")
    if record["mutation_missing_network_loss"] != "DETECTED":
        raise ValueError("Negative freshness test missing")
    if (record["ota_attempts"] != 0 or record["release_go"] is not False
            or record["production_modified"] is not False):
        raise ValueError("Unexpected firmware modification")
    if (panel["version"] != "0.115.441-dev"
            or panel["version"] != record["installed_panel_version"]):
        raise ValueError("Physical panel identity mismatch")
    if (meter["device_model"] != "SPEM-003CEBEU63"
            or meter["hardware_accepted"] is not False
            or record["physical_ct_calibration_accepted"] is not False):
        raise ValueError("Physical Shelly proof or scope changed")
    if (record["lcd_hardware_flicker_accepted"] is not False
            or record["physical_sht45_verified"] is not False
            or record["historical_qr423_recovered"] is not False):
        raise ValueError("Hardware status needs new review")


def blocker_list(history: dict, state: dict, old: dict,
                 record: dict) -> list[str]:
    """Use live tasks and refuse to reuse the obsolete .443 receipt."""
    if history["status"] != "HISTORIC_QR423_GRAPH_NOT_REPRODUCED":
        raise ValueError("Historical dependency graph status changed")
    if history["release_go"] is not False:
        raise ValueError("Unexpected historic release approval")
    if old["software"]["source_sha256"] == record["source_sha256"]:
        raise ValueError("Old .443 receipt was reused")
    if old["software"]["candidate_ota_sha256"] == (
            record["images"]["ota.bin"]["sha256"]):
        raise ValueError("Old .443 image receipt was reused")
    if old["release_go"] is not False:
        raise ValueError("Existing readiness incorrectly accepted")
    tasks = {item["id"]: item for item in state["review_433_roadmap"]["tasks"]}
    blockers = ["ORIGINAL_QR423_NINJA_PROVENANCE_NOT_REPRODUCED"]
    for name in ("R433-08", "R433-15", "R433-16", "R433-17"):
        if tasks[name]["status"] != "COMPLETED":
            blockers.append(name + "_HARDWARE_OR_FORMAL_ACCEPTANCE_OPEN")
    blockers.append("OWNER_APPROVAL_AND_PHYSICAL_447_ATTESTATION_NOT_PRESENT")
    return blockers


def collect(root: Path = ROOT) -> dict:
    """Produce source-only evidence without reading or writing devices."""
    evidence = root / BASE.relative_to(ROOT)
    state_dir = root / STATE.relative_to(ROOT)
    historic = root / HISTORIC.relative_to(ROOT)
    record = read_json(evidence / "software-evidence.json")
    panel = read_json(evidence / "panel-installed-version-readonly.json")
    meter = read_json(evidence / "shelly-3ct63-post447-readonly.json")
    old = read_json(root / "artifacts/review433-r15-sht45-physical-20261119/release-gate.json")
    history = read_json(historic / "qr423-historical-audit.json")
    state = read_json(state_dir / "firmware-progress.json")
    verify_metadata(record, panel, meter)
    pinned = verify_files(root, record)
    blockers = blocker_list(history, state, old, record)
    return {
        "stage": "R433-17-EXACT-447",
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "SOURCE_ATTESTED_RELEASE_NO_GO",
        "candidate": record["candidate_version"],
        "panel_last_readonly_version": panel["version"],
        "pinned_files": pinned,
        "stale_443_receipt_rejected": True,
        "blockers": blockers,
        "release_go": False,
        "physical_acceptance": False,
        "ota_attempts": 0,
        "device_modified": False,
    }


def main() -> None:
    """Write an exclusive report for the exact software-only review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collect()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    logger.info("EXACT447={} pins={} blockers={} ota=0",
                report["status"], len(report["pinned_files"]),
                len(report["blockers"]))


if __name__ == "__main__":
    main()
