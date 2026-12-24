#!/usr/bin/env python3
"""Attest exact .453 and source-only .454 with unwaived physical blockers."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = Path("artifacts/review433-consolidated453-454-20261119-1849")
EVIDENCE = {
    "exact453": "artifacts/review433-outage-date453-20261119/exact453-software-gate.json",
    "frozen453": "artifacts/review433-outage-date453-20261119/frozen-453/build-evidence.json",
    "ota454": "artifacts/review433-ota454-production-source-20261119/r43309-ota454-source-only-final.json",
    "owner": "artifacts/review433-owner-intent453-20261119/owner-intent453-unqualified.json",
    "panel": str(BASE / "panel-live.json"),
    "sht45": str(BASE / "sht45-live.json"),
    "settings": "artifacts/review433-settings453-20261119/r43313-settings453-lvgl96-final.json",
    "home": "artifacts/review433-home-power453-20261119/r43314-home-power453-final.json",
    "frame": "artifacts/review433-outage-atomic453-20261119/r43305-outage-atomic-partial-final.json",
    "qr423": "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119/qr423-historic-gap-forensics.json",
}
CONFIG453 = ROOT / "firmware/ukraine-status-panel-outage-date-safe-preview-0.115.453-dev.yaml"
CONFIG454 = ROOT / "firmware/ukraine-status-panel-outage-date-production-preview-0.115.454-dev.yaml"
HISTORICAL = ROOT / ".work-state/receipt-v2-owner-approval.json"


def digest(path: Path) -> str:
    """Hash evidence in bounded chunks."""
    value = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def evidence() -> tuple:
    """Load exact named evidence with per-file SHA pins."""
    records = {}
    pins = {}
    for name, path in EVIDENCE.items():
        source = ROOT / path
        if not source.is_file() or source.is_symlink():
            raise ValueError("Missing unsafe evidence: " + name)
        records[name] = json.loads(source.read_text())
        pins[name] = digest(source)
    return records, pins


def check_binaries(records: dict) -> None:
    """Require every frozen .453 image and all 618 source inputs."""
    frozen = records["frozen453"]
    exact = records["exact453"]
    if (frozen["candidate"] != "0.115.453-dev"
            or frozen["source_pin_count"] != 618
            or exact["source_pins_verified"] != 618
            or exact["release_go"] is not False):
        raise ValueError("Frozen .453 source evidence is not exact")
    if digest(CONFIG453) != frozen["config_sha256"]:
        raise ValueError("Frozen .453 YAML drifted")
    for name, image in frozen["images"].items():
        path = ROOT / image["path"]
        if digest(path) != image["sha256"]:
            raise ValueError("Frozen .453 image drifted: " + name)
        if exact["images_sha256"][name] != image["sha256"]:
            raise ValueError("Image receipt mismatched: " + name)


def check_intent(records: dict, pins: dict) -> None:
    """Keep user consent distinct from hash-bound formal release approval."""
    owner = records["owner"]
    if (owner["owner_consent_expressed"] is not True
            or owner["intent_scope_candidate"] != "0.115.453-dev"
            or owner["exact_hashes_explicitly_confirmed_by_owner"] is not False
            or owner["formal_release_approval_record_created"] is not False
            or owner["candidate_manifest_sha256"] != pins["frozen453"]
            or digest(HISTORICAL) != owner["official_owner_approval_sha256_before"]
            or json.loads(HISTORICAL.read_text())["release_version"] != "0.115.415-dev"):
        raise ValueError("Old .415 consent misinterpreted as .453 approval")


def check_physical(records: dict) -> None:
    """Read-only Native API must remain .441 and SHT45 absent."""
    panel, sht = records["panel"], records["sht45"]
    if (panel["version"] != "0.115.441-dev"
            or sht["version"] != "0.115.441-dev"
            or sht["values"]["SHT4x Status"] != "NOT DETECTED"):
        raise ValueError("Physical version/SHT45 state changed; reassess gates")
    if (records["settings"]["physical_touch_accepted"] is not False
            or records["home"]["physical_visual_accepted"] is not False
            or records["frame"]["full_r43305_acceptance"] is not False):
        raise ValueError("Host QA was incorrectly promoted to physical proof")


def check_ota454(records: dict, pins: dict) -> None:
    """Distinguish private source-only profile from compiled .453 images."""
    source = records["ota454"]
    if (source["derived_source_version"] != "0.115.454-dev"
            or source["diagnostic_preview_actions"] != 93
            or source["diagnostic_preview_production_ota_allowed"] is not False
            or source["derived_source_production_ota_policy"] != "PASS"
            or source["source_454_full_xtensa_build"] is not False
            or source["source_454_approved_by_owner"] is not False
            or source["original_453_manifest_sha256"] != pins["frozen453"]
            or digest(CONFIG454) != source["derived_config_sha256"]):
        raise ValueError(".454 source-only OTA eligibility was forged")


def check_policy(records: dict, pins: dict) -> None:
    """Reject promotion if any provenance or release evidence has changed."""
    exact = records["exact453"]
    if len(exact["release_blockers"]) != 6:
        raise ValueError("An original .453 release blocker was waived")
    if (exact["release_go"] is not False
            or records["ota454"]["release_go"] is not False
            or records["frame"]["release_go"] is not False):
        raise ValueError("Release-go claimed without required proofs")
    if records["owner"]["candidate_manifest_sha256"] != pins["frozen453"]:
        raise ValueError("Owner intent does not match exact compiled bytes")


def gather(records: dict, pins: dict) -> dict:
    """Build a non-waiving composite for the two distinct candidate roles."""
    check_binaries(records)
    check_intent(records, pins)
    check_physical(records)
    check_ota454(records, pins)
    check_policy(records, pins)
    blockers = list(records["exact453"]["release_blockers"])
    blockers += [
        "PREVIEW453_DIAGNOSTIC_API_ACTIONS_FAIL_PRIVATE_PRODUCTION_OTA",
        "R43305_GROUP_AND_DATE_NOT_IN_ATOMIC_POWER_FRAME",
    ]
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "stage": "R43317-CONSOLIDATED-453-454-PREVIEW-RELEASE-GATES",
        "status": "COMPILATION453_PASS_SOURCE454_PASS_PHYSICAL_RELEASE_NO_GO",
        "frozen_candidate": "0.115.453-dev",
        "frozen_453_source_pins": 618,
        "frozen_453_ota_sha256": records["exact453"]["images_sha256"]["ota.bin"],
        "production_source_candidate": "0.115.454-dev",
        "production_454_elf_or_ota_built": False,
        "owner_intent_for_453_received": True,
        "owner_453_exact_hash_formal_approval": False,
        "owner_intent_migrated_to_454": False,
        "last_live_panel_version": records["panel"]["version"],
        "last_live_sht45_status": records["sht45"]["values"]["SHT4x Status"],
        "open_exact453_blockers": blockers,
        "open_454_prerequisites": [
            "FULL_XTENSA_BUILD_AND_FROZEN_454_IMAGE_SHA",
            "OWNER_APPROVAL_FOR_EXACT_454_SHA",
            "PHYSICAL_AND_PROVENANCE_GATES_STILL_OPEN",
            "R43305_ATOMIC_GROUP_DATE_RENDERER_STILL_OPEN",
        ],
        "receipt_sha256": pins,
        "ota_attempts": 0,
        "device_writes": 0,
        "release_go": False,
    }


def main() -> None:
    """Write only a new immutable report; never install or modify firmware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    records, pins = evidence()
    result = gather(records, pins)
    if args.output:
        output = args.output
        if output.exists() or not output.parent.is_dir():
            parser.error("Output path must be new in an existing directory")
        with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL |
                              os.O_WRONLY, 0o600), "w") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    logger.info("R43317_CONSOLIDATED=PASS_RELEASE_NO_GO "
                "exact453_open={} build454=NO ota=0",
                len(result["open_exact453_blockers"]))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        logger.error("R43317_CONSOLIDATED=FAIL_CLOSED {}", error)
        raise SystemExit(2) from error
