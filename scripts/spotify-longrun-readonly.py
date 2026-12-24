#!/usr/bin/env python3
"""Measure Spotify auth/playback continuity with protected GET requests only."""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
HELPERS = ROOT / "tests"
sys.path.insert(0, str(HELPERS))
from history_native_api_common import secret_value  # noqa: E402

AUTH_KEYS = ("ok", "state", "session_storage")
PLAYER_KEYS = ("ok", "connected", "playing", "snapshot_valid", "command_busy")


def parse_args() -> argparse.Namespace:
    """Parse bounded, explicitly read-only monitoring arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--address", required=True)
    parser.add_argument("--duration-seconds", type=int, default=300)
    parser.add_argument("--interval-seconds", type=int, default=15)
    parser.add_argument("--timeout-seconds", type=int, default=9)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not 60 <= args.duration_seconds <= 1800:
        parser.error("duration must be 60..1800 seconds")
    if not 5 <= args.interval_seconds <= 120:
        parser.error("interval must be 5..120 seconds")
    if not 3 <= args.timeout_seconds <= 20:
        parser.error("HTTP timeout must be 3..20 seconds")
    if not args.address.replace(".", "").isdigit():
        parser.error("address must be a numeric IPv4 address")
    return args


def make_opener(config: Path, address: str) -> urllib.request.OpenerDirector:
    """Create a Digest-authenticated opener without exposing the password."""
    origin = f"http://{address}"
    manager = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    manager.add_password(
        None, origin, "admin", secret_value(config, "web_server_password")
    )
    handler = urllib.request.HTTPDigestAuthHandler(manager)
    return urllib.request.build_opener(handler)


def safe_get(opener: urllib.request.OpenerDirector, url: str,
             names: tuple, timeout: int) -> dict:
    """Fetch JSON via GET and retain only allowlisted scalar fields."""
    request = urllib.request.Request(
        url, method="GET", headers={"Cache-Control": "no-store"},
    )
    with opener.open(request, timeout=timeout) as response:
        if response.status != 200:
            raise ValueError("Non-200 response")
        body = response.read(8193)
    if len(body) > 8192:
        raise ValueError("Oversized response")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Unexpected JSON structure")
    return {
        name: data.get(name) if type(data.get(name)) in (str, bool, int)
        else None
        for name in names
    }


def capture_sample(opener: urllib.request.OpenerDirector,
                   origin: str, timeout: int) -> dict:
    """Collect non-sensitive auth and playback fields, never raw responses."""
    sample = {
        "timestamp_kyiv": datetime.now(ZoneInfo("Europe/Kyiv")).isoformat(),
        "auth": None,
        "player": None,
        "error_class": None,
    }
    try:
        sample["auth"] = safe_get(
            opener, origin + "/usp/spotify/auth/status", AUTH_KEYS, timeout
        )
        sample["player"] = safe_get(
            opener, origin + "/usp/spotify/player/status", PLAYER_KEYS, timeout
        )
    except urllib.error.HTTPError as error:
        sample["error_class"] = f"HTTP_{error.code}"
    except Exception as error:
        sample["error_class"] = type(error).__name__
    return sample


def classify_status(samples: list[dict], valid: list[dict],
                    active: list[dict], errors: list[str]) -> str:
    """Require observations and explicit playback state before any PASS."""
    if not samples:
        return "NO_GO_NO_SAMPLES"
    if errors:
        return "NO_GO_GET_ERRORS"
    expected = {"ok": True, "state": "connected", "session_storage": "local"}
    if any(not isinstance(x.get("auth"), dict)
           or x["auth"] != expected or x["auth"].get("ok") is not True
           for x in valid):
        return "NO_GO_AUTH_CHANGED"
    if any(not isinstance(x.get("player"), dict)
           or x["player"].get("ok") is not True for x in valid):
        return "NO_GO_PLAYER_API"
    if any(type(x["player"].get("playing")) is not bool for x in valid):
        return "NO_GO_PLAYER_STATE_UNKNOWN"
    if any(x["player"].get("connected") is not True for x in active):
        return "NO_GO_ACTIVE_PLAYER_DISCONNECTED"
    if any(x["player"].get("snapshot_valid") is not True for x in active):
        return "NO_GO_ACTIVE_PLAYER_SNAPSHOT"
    if len(active) == len(samples):
        return "PASS_AUTH_AND_PLAYBACK_STABLE_SHORT_WINDOW"
    if not active:
        return "PASS_AUTH_STABLE_PLAYER_IDLE_NO_AUDIO_PROOF"
    return "PASS_AUTH_STABLE_PARTIAL_PLAYBACK_NO_AUDIO_PROOF"


def classify(samples: list[dict]) -> dict:
    """Classify bounded status evidence without claiming audible playback."""
    errors = [x["error_class"] for x in samples if x["error_class"]]
    valid = [x for x in samples if not x["error_class"]]
    active = [x for x in valid if isinstance(x.get("player"), dict)
              and x["player"].get("playing") is True]
    return {
        "status": classify_status(samples, valid, active, errors),
        "samples": len(samples),
        "playing_samples": len(active),
        "snapshot_valid_samples": sum(
            isinstance(x.get("player"), dict)
            and x["player"].get("snapshot_valid") is True for x in samples
        ),
        "request_error_classes": errors,
        "independent_audible_proof": False,
        "long_term_stability_proven": False,
    }


def monitor(args: argparse.Namespace,
            opener: urllib.request.OpenerDirector) -> tuple[dict, Path]:
    """Write timestamped safe telemetry while polling until the deadline."""
    path = args.output
    summary_path = path.with_name(path.stem + "-summary.json")
    if path.exists() or summary_path.exists():
        raise FileExistsError("Refusing to overwrite monitoring evidence")
    origin = f"http://{args.address}"
    deadline = time.monotonic() + args.duration_seconds
    samples = []
    with path.open("x", encoding="utf-8") as output:
        os.chmod(path, 0o600)
        while True:
            sample = capture_sample(opener, origin, args.timeout_seconds)
            samples.append(sample)
            output.write(json.dumps(sample, ensure_ascii=False) + "\n")
            output.flush()
            logger.info(
                "sample={} auth={} playing={} error={}",
                len(samples), (sample["auth"] or {}).get("state"),
                (sample["player"] or {}).get("playing"), sample["error_class"]
            )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(args.interval_seconds, remaining))
        os.fsync(output.fileno())
    result = classify(samples)
    result["duration_seconds"] = args.duration_seconds
    result["trace_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    result["trace_path"] = str(path)
    with summary_path.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
    return result, summary_path


def main() -> int:
    """Execute a bounded read-only check and publish PASS/NO_GO summary."""
    args = parse_args()
    if args.output.is_symlink() or args.output.parent.is_symlink():
        raise SystemExit("Refusing output through a symlink")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    opener = make_opener(args.config, args.address)
    result, summary = monitor(args, opener)
    logger.info("RESULT={} observations={}", result["status"], result["samples"])
    logger.info("SUMMARY={}", summary)
    return 0 if result["status"].startswith("PASS") else 2


if __name__ == "__main__":
    raise SystemExit(main())
