#!/usr/bin/env python3
"""Offline checks for safe read-only Spotify monitoring."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
import tempfile
from unittest.mock import Mock


def require(ok: bool, label: str) -> None:
    """Keep every offline check active under optimized Python."""
    if not ok:
        raise AssertionError(label)


def load_script(path: Path) -> ModuleType:
    """Import the staged script while keeping the tests entirely offline."""
    spec = importlib.util.spec_from_file_location("spotify_longrun", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def good_sample(playing: bool = True) -> dict:
    """Generate a token-free, healthy sample."""
    return {
        "auth": {"ok": True, "state": "connected",
                 "session_storage": "local"},
        "player": {"ok": True, "connected": True,
                   "snapshot_valid": True, "playing": playing},
        "error_class": None,
    }


def classify_cases(module: ModuleType) -> int:
    """Separate normal idle snapshots from active playback failures."""
    good = [good_sample() for _ in range(3)]
    require(module.classify(good)['status'].startswith('PASS_AUTH_AND'), 'original line 33')
    idle = good_sample(False)
    idle["player"]["snapshot_valid"] = False
    require(module.classify([idle])['status'] == 'PASS_AUTH_STABLE_PLAYER_IDLE_NO_AUDIO_PROOF', 'original line 36')
    require(module.classify([good_sample(), idle])['status'] == 'PASS_AUTH_STABLE_PARTIAL_PLAYBACK_NO_AUDIO_PROOF', 'original line 38')
    reauth = good_sample()
    reauth["auth"]["state"] = "reauth"
    require(module.classify([reauth])['status'] == 'NO_GO_AUTH_CHANGED', 'original line 42')
    bad_api = good_sample()
    bad_api["player"]["ok"] = False
    require(module.classify([bad_api])['status'] == 'NO_GO_PLAYER_API', 'original line 45')
    disconnected = good_sample()
    disconnected["player"]["connected"] = False
    require(module.classify([disconnected])['status'] == 'NO_GO_ACTIVE_PLAYER_DISCONNECTED', 'original line 48')
    stale_active = good_sample()
    stale_active["player"]["snapshot_valid"] = False
    require(module.classify([stale_active])['status'] == 'NO_GO_ACTIVE_PLAYER_SNAPSHOT', 'original line 52')
    error = good_sample()
    error["error_class"] = "HTTP_429"
    require(module.classify([error])['status'] == 'NO_GO_GET_ERRORS', 'original line 56')
    return 8


def safe_response_cases(module: ModuleType) -> int:
    """Verify GET method, bounded allowlist and no credential exposure."""
    class Response:
        """Mocked local response with no network access."""
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, _: int) -> bytes:
            """Return a synthetic allowlist response."""
            return json.dumps({
                "ok": True, "state": "connected",
                "session_storage": "local",
                "access_token": "CANARY_TOKEN_PRIVATE",
            }).encode()

    opener = Mock()
    opener.open.return_value = Response()
    data = module.safe_get(
        opener, "http://192.0.2.1/usp/spotify/auth/status",
        module.AUTH_KEYS, 7
    )
    require(data == {'ok': True, 'state': 'connected', 'session_storage': 'local'}, 'original line 84')
    request = opener.open.call_args.args[0]
    require(request.get_method() == 'GET', 'original line 87')
    require('CANARY' not in json.dumps(data), 'original line 88')
    return 3


def script_safety_cases(path: Path) -> int:
    """Reject commands that could control Spotify, reboot or change config."""
    source = path.read_text()
    required = (
        'method="GET"', "HTTPDigestAuthHandler", "safe_get(",
        "request_error_classes", "trace_sha256", "--help",
    )
    required = required[:-1]
    require(all((term in source for term in required)), 'original line 100')
    require('button_command(' not in source, 'original line 101')
    require('POST' not in source and 'PUT' not in source, 'original line 102')
    return 3


def incomplete_cases(module: ModuleType) -> int:
    """Reject absent or ambiguous evidence while retaining explicit idle."""
    require(module.classify([])["status"] == "NO_GO_NO_SAMPLES", "empty")
    for value in (None, 0, 1, "false", "true"):
        row = good_sample()
        row["player"]["playing"] = value
        require(module.classify([row])["status"] ==
                "NO_GO_PLAYER_STATE_UNKNOWN", "unknown playing")
    row = good_sample()
    del row["player"]["playing"]
    require(module.classify([good_sample(), row])["status"] ==
            "NO_GO_PLAYER_STATE_UNKNOWN", "missing playing")
    for value in (None, [], "bad"):
        row = good_sample()
        row["player"] = value
        require(module.classify([row])["status"] ==
                "NO_GO_PLAYER_API", "invalid player object")
    row = good_sample()
    row["auth"]["ok"] = 1
    require(module.classify([row])["status"] ==
            "NO_GO_AUTH_CHANGED", "numeric auth flag")
    row = good_sample()
    row["player"] = None
    row["error_class"] = "HTTP_429"
    result = module.classify([row])
    require(result["status"] == "NO_GO_GET_ERRORS"
            and result["snapshot_valid_samples"] == 0, "failed request")
    result = module.classify([good_sample(False)])
    require(result["status"] == "PASS_AUTH_STABLE_PLAYER_IDLE_NO_AUDIO_PROOF"
            and not result["independent_audible_proof"]
            and not result["long_term_stability_proven"], "idle evidence")
    return 13


def main() -> None:
    """Run offline regression without any network access."""
    path = (Path(__file__).resolve().parents[1] / "scripts" /
            "spotify-longrun-readonly.py")
    module = load_script(path)
    checks = (classify_cases(module) + safe_response_cases(module)
              + script_safety_cases(path) + incomplete_cases(module))
    print(f"SPOTIFY_LONGRUN_READONLY_NATIVE=PASS checks={checks} network=none")


if __name__ == "__main__":
    main()
