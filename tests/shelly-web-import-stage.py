#!/usr/bin/env python3
"""Stage an offline safe Shelly backup import, without applying settings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from loguru import logger


HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,63}$")


def valid_host(value):
    """Accept a plain host only, never an URL or stale guessed default."""
    return (isinstance(value, str) and bool(HOST.fullmatch(value))
            and not value.endswith(".") and ".." not in value)


def read_enabled(value):
    """Normalize exactly the values exported by current safe backups."""
    if type(value) is bool:
        return value
    if value in ("ON", "OFF"):
        return value == "ON"
    raise ValueError("Invalid Shelly enabled state")


def read_port(value):
    """Accept JSON integer or canonical numeric string from v1 Web UI."""
    if type(value) is int:
        port = value
    elif type(value) is float and value.is_integer():
        port = int(value)
    elif isinstance(value, str) and value.isascii() and value.isdecimal():
        port = int(value)
    else:
        raise ValueError("Invalid Shelly port")
    if not 1 <= port <= 65535:
        raise ValueError("Shelly port out of range")
    return port


def validate_combination(data):
    """Require an unambiguous selection for future model profiles."""
    model = data["model"]
    profile = data["profile"]
    phase = data["phase"]
    channel = data["channel"]
    if model == "Unconfigured":
        return profile == "Unconfigured" and phase == channel == "None"
    if model == "Pro EM-50":
        return profile == "EM1" and phase == "None" and channel in (
            "Channel 0", "Channel 1")
    if model == "Pro 3EM" and profile == "EM1":
        return phase == "None" and channel in (
            "Channel 0", "Channel 1", "Channel 2")
    if model == "Pro 3EM" and profile == "Triphase":
        return phase in ("A", "B", "C") and channel == "None"
    if model == "Pro 3EM 3CT63":
        return (profile == "Triphase" and phase in ("A", "B", "C")
                and channel == "None")
    return False


def source_settings(document):
    """Preserve a known v1 host/channel without assuming an identity."""
    if not isinstance(document, dict):
        raise ValueError("Backup must contain a JSON object")
    version = document.get("schema")
    block = document.get("settings")
    if version not in ("usp-safe-config-v1", "usp-safe-config-v2"):
        raise ValueError("Unsupported backup schema")
    if not isinstance(block, dict) or not isinstance(block.get("shelly"), dict):
        raise ValueError("Missing Shelly settings")
    return version, block["shelly"]


def convert_backup(document, previous_default_host=None):
    """Quarantine imported settings until device identity is verified."""
    version, block = source_settings(document)
    host, port = block.get("host"), read_port(block.get("port"))
    if not valid_host(host):
        raise ValueError("Invalid host")
    enabled = read_enabled(block.get("enabled"))
    if previous_default_host is not None and not valid_host(
            previous_default_host):
        raise ValueError("Invalid previous default host")
    if version == "usp-safe-config-v1" and any(
            key in block for key in ("model", "profile", "phase")):
        raise ValueError("Legacy backup must not claim device identity")
    selection = {
        "model": block.get("model", "Unconfigured"),
        "profile": block.get("profile", "Unconfigured"),
        "phase": block.get("phase", "None"),
        "channel": block.get("channel", "None"),
    }
    if version == "usp-safe-config-v1":
        if selection["channel"] not in ("Channel 0", "Channel 1"):
            raise ValueError("Unsupported legacy Shelly channel")
    elif not validate_combination(selection):
        raise ValueError("Unsupported model, profile, phase or channel")
    return {
        "status": "PENDING_DEVICE_IDENTITY_CONFIRMATION",
        "source_schema": version, "host": host, "port": port,
        **selection, "requested_enabled": enabled, "enabled": False,
        "requires_explicit_device_validation": True,
        "device_contacted": False, "settings_applied": False,
        "host_mismatch_notice": (
            "SAVED_HOST_DIFFERS_FROM_OLD_DEFAULT"
            if previous_default_host is not None
            and previous_default_host != host else "NONE"),
        "network_auto_discovery": False,
    }


def main():
    """Write a staged plan, never perform device or Web UI actions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-default-host",
                        help="Optional historical default, comparison only")
    args = parser.parse_args()
    if not args.input.is_file() or args.output.exists():
        parser.error("Input must exist and output must not exist")
    if not args.output.parent.is_dir():
        parser.error("Output parent directory must exist")
    try:
        plan = convert_backup(json.loads(args.input.read_text()),
                              args.previous_default_host)
    except (ValueError, TypeError) as error:
        logger.error("SHELLY_WEB_IMPORT_STAGE=FAIL {}", error)
        raise SystemExit(2) from None
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(plan, stream, indent=2)
        stream.write("\n")
    logger.info("SHELLY_WEB_IMPORT_STAGE=PASS status={}", plan["status"])


if __name__ == "__main__":
    main()
