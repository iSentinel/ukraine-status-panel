#!/usr/bin/env python3
"""Prevent approved owner intent from overriding .453 preview OTA policy."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/check-ota453-release-eligibility.py"
RECEIPT = ROOT / ("artifacts/review433-source-profile453-20261119/"
                  "ota453-production-blocked.json")
OWNER = ROOT / ("artifacts/review433-owner-intent453-20261119/"
                "owner-intent453-unqualified.json")


def module():
    """Import the non-mutating profile policy without invoking CLI."""
    spec = importlib.util.spec_from_file_location("ota453_policy", SOURCE)
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


def main() -> None:
    """Require encrypted transport with diagnostic API rejection."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    policy = module()
    saved = json.loads(RECEIPT.read_text())
    current = policy.inspect()
    for key in ("candidate", "status", "config_sha256",
                "api_action_count", "production_policy_error",
                "encrypted_ota_transport", "release_go"):
        if saved[key] != current[key]:
            raise ValueError("Exact .453 preview policy changed")
    assert current["api_action_count"] == 93
    assert not current["production_policy_pass"]
    owner = json.loads(OWNER.read_text())
    assert owner["owner_consent_expressed"]
    assert not owner["exact_hashes_explicitly_confirmed_by_owner"]
    result = subprocess.run(
        [sys.executable, str(SOURCE)], capture_output=True, timeout=30)
    if result.returncode != 3:
        raise ValueError("Preview .453 OTA was not blocked")
    logger.info("OTA453_PREVIEW_PRODUCTION_GATE=PASS "
                "encrypted=1 actions=93 owner_intent_only=1 "
                "production=NO_GO")


if __name__ == "__main__":
    main()
