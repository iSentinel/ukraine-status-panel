#!/usr/bin/env python3
"""Test multiple signed publishers and reject untrusted WSGI requests."""

import argparse
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = runpy.run_path(str(ROOT / "scripts/ai-quota470-status-wsgi.py"))
AGG = BRIDGE["AGG"]
COL = AGG["COL"]
NOW = 1795400000


def write(path, value):
    """Write private fixture data."""
    path.write_text(json.dumps(value))
    path.chmod(0o600)


def fixtures(directory):
    """Enroll each provider to a distinct key and physical slot."""
    sources = ["codex.app-server", "claude.status-line",
               "antigravity.status-line", "copilot.sdk"]
    publishers = {}
    for i, source in enumerate(sources):
        name = "private-publisher-" + str(i)
        publishers[name] = [{"provider_index": i, "window_index": 0,
                             "account": "private-account", "pool": "private-pool",
                             "source": source, "window_minutes": 300}]
        key = bytes([i + 1]) * 32
        path = directory / (name + ".key")
        path.write_text(key.hex())
        path.chmod(0o600)
    config = {"schema": 1, "publishers": publishers}
    registry = directory / "registry.json"
    write(registry, config)
    for i, name in enumerate(publishers):
        row = {"provider_index": i, "window_index": 0,
               "remaining_percent": 80 - i * 10,
               "observed_at": NOW - i * 40, "reset_at": NOW + 180,
               "window_minutes": 300}
        packet = COL["SEAL"]["seal"](config, name, [row],
                                    bytes([i + 1]) * 32, NOW - i * 10)
        write(directory / (name + ".json"), packet)
    return registry, config


def get_status(registry, directory, now=NOW):
    """Verify all slots through real enrollment and HMAC checks."""
    return AGG["aggregate"](registry, directory, now)


def test_isolation(registry, directory):
    """Invalid, missing and expired packets must not affect other slots."""
    valid = get_status(registry, directory)
    assert len(valid["windows"]) == 8
    assert [w["remaining_percent"] for w in valid["windows"][::2]] == [80, 70, 60, 50]
    assert all(w["state"] == "not_enrolled" for w in valid["windows"][1::2])
    assert [w["valid_until"] for w in valid["windows"][::2]] == [NOW + x for x in (120, 110, 100, 90)]
    assert "private-" not in json.dumps(valid)
    path = directory / "private-publisher-1.json"
    original = path.read_text()
    path.write_text('{"payload":{},"hmac":"bad"}')
    assert get_status(registry, directory)["windows"][2]["state"] == "invalid_or_expired"
    path.write_text("[1,2]")
    assert get_status(registry, directory)["windows"][2]["state"] == "invalid_or_expired"
    path.unlink()
    assert get_status(registry, directory)["windows"][2]["state"] == "missing"
    path.symlink_to(directory / "private-publisher-0.json")
    assert get_status(registry, directory)["windows"][2]["state"] == "invalid_or_expired"
    path.unlink()
    path.write_text(original)
    path.chmod(0o600)
    varied = get_status(registry, directory, NOW + 100)["windows"]
    assert varied[0]["state"] == "verified" and varied[6]["state"] == "invalid_or_expired"
    assert "remaining_percent" not in varied[6]
    return 5


def request(app, **changes):
    """Invoke the adapter without opening any actual network listener."""
    env = {"REMOTE_USER": "operator", "wsgi.url_scheme": "https",
           "HTTP_HOST": "panel.example.test", "PATH_INFO": BRIDGE["ROUTE"],
           "QUERY_STRING": "", "REQUEST_METHOD": "GET", "wsgi.input": BytesIO()}
    env.update(changes)
    result = []
    body = b"".join(app(env, lambda status, headers: result.extend((status, dict(headers)))))
    assert int(result[1]["Content-Length"]) == len(body)
    assert result[1]["Cache-Control"] == "no-store, private"
    assert "Access-Control-Allow-Origin" not in result[1]
    return result[0][:3], json.loads(body)


def test_bridge(registry, directory):
    """Verify authentication boundary, same-origin guard and GET-only route."""
    app = BRIDGE["create_app"](registry, directory, "operator",
                               "https://panel.example.test", lambda: NOW)
    assert request(app)[0] == "200"
    cases = [
        ("401", {"REMOTE_USER": "", "HTTP_X_REMOTE_USER": "operator"}),
        ("401", {"REMOTE_USER": "other"}),
        ("403", {"wsgi.url_scheme": "http"}),
        ("403", {"HTTP_HOST": "evil.example"}),
        ("403", {"HTTP_ORIGIN": "https://evil.example"}),
        ("403", {"HTTP_SEC_FETCH_SITE": "cross-site"}),
        ("404", {"PATH_INFO": "/wrong"}),
        ("404", {"QUERY_STRING": "key=secret"}),
        ("405", {"REQUEST_METHOD": "POST"}),
        ("400", {"CONTENT_LENGTH": "1"}),
    ]
    for expected, changes in cases:
        code, data = request(app, **changes)
        assert code == expected and data == {"error": "request_rejected"}
    path = directory / "private-publisher-3.key"
    path.write_text((bytes([1]) * 32).hex())
    assert request(app) == ("503", {"error": "unavailable"})
    return len(cases) + 1


def main():
    """Run bounded temporary fixtures only."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        registry, _ = fixtures(directory)
        count = test_isolation(registry, directory) + test_bridge(registry, directory)
    logger.info("AI_AGGREGATE_BRIDGE=PASS positive=2 negative_or_isolation={} network=0", count)


if __name__ == "__main__":
    main()
