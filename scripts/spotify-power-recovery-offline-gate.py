#!/usr/bin/env python3
"""Classify post-outage Spotify evidence offline; never contact a device."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
from pathlib import Path

from loguru import logger


def parse_args() -> argparse.Namespace:
    """Parse paths for existing evidence and an immutable result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def evidence_is_fresh(data: dict) -> bool:
    """Require timezone-aware readings after the power-restoration event."""
    try:
        start = datetime.fromisoformat(data["restored_at_kyiv"])
        names = ("shelly", "native", "spotify")
        if start.utcoffset() is None:
            return False
        current = datetime.now(timezone.utc)
        latest_allowed = current + timedelta(minutes=2)
        oldest_allowed = current - timedelta(hours=1)
        if start < oldest_allowed or start > latest_allowed:
            return False
        for name in names:
            observed = datetime.fromisoformat(
                data[name]["checked_at_kyiv"]
            )
            if observed.utcoffset() is None:
                return False
            if observed < oldest_allowed or observed > latest_allowed:
                return False
            if not timedelta() <= observed - start <= timedelta(hours=1):
                return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def owner_observation_is_fresh(data: dict, owner: dict) -> bool:
    """Accept owner testimony only when timed after this restoration."""
    try:
        restored = datetime.fromisoformat(data["restored_at_kyiv"])
        observed = datetime.fromisoformat(owner["observed_at_kyiv"])
        if observed.utcoffset() is None:
            return False
        now = datetime.now(timezone.utc)
        if observed < now - timedelta(hours=1):
            return False
        if observed > now + timedelta(minutes=2):
            return False
        return timedelta() <= observed - restored <= timedelta(hours=1)
    except (KeyError, TypeError, ValueError):
        return False


def shelly_voltage_window_safe(shelly: dict) -> bool:
    """Require an actual bounded finite EM1 voltage sampling window."""
    values = shelly.get("voltages")
    if type(values) is not list or not 3 <= len(values) <= 12:
        return False
    if any(type(v) not in (int, float) or not math.isfinite(v)
           for v in values):
        return False
    if any(v <= 207.0 or v >= 253.0 for v in values):
        return False
    return max(values) - min(values) <= 5.0


def classify(data: dict) -> str:
    """Keep a power loss distinct from auth loss or playback inactivity."""
    if data.get("owner_reports_power_restored") is not True:
        return "NO_GO_POWER_RESTORATION_NOT_CONFIRMED"
    shelly = data.get("shelly")
    if not isinstance(shelly, dict):
        return "NO_GO_SHELLY_READBACK_NOT_NORMAL"
    if (shelly.get("status") != "GO_NORMAL_VOLTAGE_OBSERVED"
            or not shelly_voltage_window_safe(shelly)):
        return "NO_GO_SHELLY_READBACK_NOT_NORMAL"
    if not all(isinstance(data.get(key), dict)
               for key in ("native", "spotify")):
        return "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE"
    if not evidence_is_fresh(data):
        return "NO_GO_POST_OUTAGE_EVIDENCE_MISSING_OR_STALE"
    native = data.get("native", {})
    if native.get("identity_checked") is not True:
        return "NO_GO_NATIVE_IDENTITY_NOT_VERIFIED"
    if native.get("version") != "0.115.422-dev":
        return "NO_GO_INSTALLED_VERSION_NOT_422"
    auth = data.get("spotify", {})
    if (auth.get("state") != "connected"
            or auth.get("session_storage") not in ("local", "hardware")):
        return "NO_GO_SPOTIFY_AUTH_NOT_RESTORED"
    owner = data.get("owner_observation")
    if not isinstance(owner, dict):
        owner = {}
    required = ("audio_audible", "controls_work", "artwork_updates",
                "artwork_no_flicker")
    if (not all(owner.get(name) is True for name in required)
            or not owner_observation_is_fresh(data, owner)):
        return "READY_FOR_OWNER_AUDIO_VISUAL_CHECK"
    return "OWNER_REPORT_COMPLETE_REQUIRES_PROVENANCE_REVIEW"


def strict_saved_evidence(path: Path):
    """Read exactly one bounded, unambiguous saved JSON snapshot."""
    shared = Path(__file__).resolve().parents[1] / (
        "tests/lcd-session-compare.py")
    spec = spec_from_file_location("usp_recovery_pinned_json", shared)
    validator = module_from_spec(spec)
    spec.loader.exec_module(validator)
    payload = validator.read_source(path, maximum=131072)
    validator.check_json_depth(payload)
    try:
        data = json.loads(payload, object_pairs_hook=validator.unique_object,
                          parse_constant=validator.reject_constant,
                          parse_float=validator.strict_float)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ValueError("Malformed or ambiguous restoration JSON") from exc
    if type(data) is not dict:
        raise ValueError("Restoration evidence must be one JSON object")
    return data, sha256(payload).hexdigest()


def main() -> int:
    """Assess supplied offline data and return a clear status."""
    args = parse_args()
    if args.input.resolve() == args.output.resolve():
        raise SystemExit("Input and output must be different")
    if args.output.exists() or args.output.is_symlink():
        raise SystemExit("Output exists; evidence cannot be overwritten")
    try:
        data, input_sha256 = strict_saved_evidence(args.input)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Unsafe saved restoration evidence: {exc}") from exc
    status = classify(data)
    result = {
        "status": status,
        "offline_classification_only": True,
        "input_sha256": input_sha256,
        "input_bytes_bounded_and_unique_fields": True,
        "independent_device_provenance_verified": False,
        "release_415_promoted": False,
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    logger.info("SPOTIFY_POWER_RECOVERY_GATE={}", status)
    return 0 if status.startswith(("READY_", "OWNER_REPORT_")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
