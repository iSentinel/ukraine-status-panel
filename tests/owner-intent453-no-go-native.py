#!/usr/bin/env python3
"""Bind owner intent to exact .453 inputs without bypassing release gates."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts/review433-outage-date453-20261119"
RECORD = ROOT / ("artifacts/review433-owner-intent453-20261119/"
                 "owner-intent453-unqualified.json")
OLD = ROOT / ".work-state/receipt-v2-owner-approval.json"
FROZEN = ARTIFACTS / "frozen-453"


def digest(path: Path) -> str:
    """Read a small source receipt or pinned ELF efficiently."""
    value = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def validate(data: dict) -> None:
    """Refuse intent as formal hash confirmation or physical approval."""
    expected = {
        "schema": "usp-owner-consent-intent-v1",
        "source": "user_message_current_chat",
        "user_statement": "Owner Approval ДАЮ",
        "intent_scope_candidate": "0.115.453-dev",
        "candidate_source_pin_count": 618,
        "owner_consent_expressed": True,
        "exact_hashes_explicitly_confirmed_by_owner": False,
        "formal_release_approval_record_created": False,
        "independent_signature_present": False,
        "six_release_gates_waived": False,
        "firmware_writes": 0,
        "ota_attempts": 0,
        "release_go": False,
        "status": "USER_OWNER_INTENT_ACKNOWLEDGED_FORMAL_RELEASE_NO_GO",
    }
    if any(data.get(k) != v for k, v in expected.items()):
        raise ValueError("Owner intent was promoted into release acceptance")
    if digest(FROZEN / "build-evidence.json") != data["candidate_manifest_sha256"]:
        raise ValueError("Exact .453 manifest changed")
    if digest(OLD) != data["official_owner_approval_sha256_before"]:
        raise ValueError("Old historical .415 owner record changed")
    if json.loads(OLD.read_text())["release_version"] != "0.115.415-dev":
        raise ValueError("Historical owner approval was overwritten")


def images(data: dict) -> None:
    """Bind all three images and preserve their independent SHA pins."""
    pins = {
        "ota.bin": "52ebb7f51493b19377e4509c09a4e4a05ded8e6e39c71d761d52fa7d1d0ed576",
        "factory.bin": "3e65183ca25c8e83305f2acc04b6f7b207950f6872229641e87a9f4a87187018",
        "elf": "c6e25579312284f22ebae99a462e169248e3d09832f89ad89c9248e1915bdfe8",
    }
    if data.get("candidate_frozen_images_sha256") != pins:
        raise ValueError("Owner intent references a different firmware image")
    for name, expected in pins.items():
        if digest(FROZEN / ("firmware." + name)) != expected:
            raise ValueError("Frozen .453 image was modified")


def mutations(data: dict) -> int:
    """Reject seven intentional misstatements or candidate substitutions."""
    fields = (
        ("intent_scope_candidate", "0.115.415-dev"),
        ("exact_hashes_explicitly_confirmed_by_owner", True),
        ("formal_release_approval_record_created", True),
        ("six_release_gates_waived", True),
        ("release_go", True),
        ("ota_attempts", 1),
        ("candidate_manifest_sha256", "0" * 64),
    )
    found = 0
    for name, wrong in fields:
        altered = deepcopy(data)
        altered[name] = wrong
        try:
            validate(altered)
        except ValueError:
            found += 1
    return found


def main() -> None:
    """Check owner intent and independent formal .453 release NO_GO."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = json.loads(RECORD.read_text())
    validate(data)
    images(data)
    if mutations(data) != 7:
        raise ValueError("Owner-intent mutation was not rejected")
    release = json.loads((ARTIFACTS / "exact453-software-gate.json").read_text())
    assert release["release_go"] is False
    assert len(release["release_blockers"]) == 6
    logger.info("OWNER_INTENT453_NATIVE=PASS"
                " mutations=7 official_415_unchanged=True "
                "formal_release=NO_GO ota=0")


if __name__ == "__main__":
    main()
