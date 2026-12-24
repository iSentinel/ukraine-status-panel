#!/usr/bin/env python3
"""Fail closed for encrypted .453 preview OTA that still exposes API actions."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ota_profile import encrypted_ota, field, mapping, read_source, validate_private_profile


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ("firmware/ukraine-status-panel-outage-date-safe-"
                 "preview-0.115.453-dev.yaml")
FROZEN = ROOT / ("artifacts/review433-outage-date453-20261119/"
                 "frozen-453/build-evidence.json")
PIN = "5e5549da403c75b5c53b53badec149920e53729c45a57a6178242a025f95d329"
BLOCKER = "Production OTA cannot contain API actions/services"


def source_policy(text: str) -> dict:
    """Check explicit encrypted transport without reading any secret value."""
    node, _root = read_source(text)
    transport = encrypted_ota(field(node, "ota"))
    api = mapping(field(node, "api"), "api")
    action_items = api.get("actions")
    actions = len(action_items.value) if hasattr(action_items, "value") else 0
    rejected = ""
    try:
        validate_private_profile(CONFIG, text)
    except RuntimeError as error:
        rejected = str(error)
    return {
        "encrypted_ota_transport": transport,
        "has_api_actions": "actions" in api,
        "api_action_count": actions,
        "production_policy_error": rejected,
        "production_policy_pass": not rejected,
    }


def inspect() -> dict:
    """Tie the runtime policy finding to the immutable .453 build."""
    if sha256(CONFIG.read_bytes()).hexdigest() != PIN:
        raise ValueError("Exact .453 source config changed")
    manifest = json.loads(FROZEN.read_text())
    if (manifest["candidate"] != "0.115.453-dev"
            or manifest["config_sha256"] != PIN
            or manifest["release_go"] is not False):
        raise ValueError("Unknown .453 candidate/OTA context")
    details = source_policy(CONFIG.read_text())
    if (details["encrypted_ota_transport"] is not True
            or details["has_api_actions"] is not True
            or details["api_action_count"] < 1
            or details["production_policy_error"] != BLOCKER):
        raise ValueError("Pinned preview/production policy assumptions changed")
    return {
        "timestamp": datetime.now().astimezone().isoformat(),
        "status": "ENCRYPTED_PREVIEW453_PRODUCTION_OTA_BLOCKED",
        "candidate": "0.115.453-dev",
        "config_sha256": PIN,
        "compiled_manifest_sha256": sha256(FROZEN.read_bytes()).hexdigest(),
        **details,
        "separate_production_profile_required": True,
        "new_build_required_after_profile_change": True,
        "owner_intent_does_not_waive_policy": True,
        "ota_attempts": 0, "device_writes": 0, "release_go": False,
    }


def main() -> None:
    """Emit a read-only receipt and exit 3 while production OTA is blocked."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect()
    if args.output is not None:
        if args.output.exists() or not args.output.parent.is_dir():
            parser.error("Output must be new in an existing directory")
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT |
                              os.O_EXCL, 0o600), "w") as stream:
            json.dump(result, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    logger.warning("R43309_PREVIEW453_ENCRYPTED=PASS "
                   "PRODUCTION_OTA=BLOCKED actions={}",
                   result["api_action_count"])
    raise SystemExit(3)


if __name__ == "__main__":
    main()
