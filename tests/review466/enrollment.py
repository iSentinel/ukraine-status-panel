#!/usr/bin/env python3
"""Synthetic publisher authentication and slot enrollment tests."""

import argparse
from copy import deepcopy
import hashlib
import hmac
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

API = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                         "scripts/ai-quota466-enrollment.py"))
NOW = 1800000000
KEY = bytes(range(32))


def fixture():
    """Return test-only enrollment and signed observation body."""
    binding = dict(provider_index=0, window_index=0, account="local-alias",
                   pool="short", source="codex.app-server", window_minutes=300)
    config = {"schema": 1, "publishers": {"pc": [binding]}}
    args = dict(provider_index=0, window_index=0, window_minutes=300,
                remaining_percent=37.5, observed_at=NOW - 60,
                reset_at=NOW + 3600)
    body = {"schema": 1, "publisher": "pc", "issued_at": NOW,
            "windows": [{"binding": deepcopy(binding), "args": args}]}
    return config, body


def signed(body):
    """Generate fixture HMAC with a deliberately public test key."""
    return {"payload": body, "hmac": hmac.new(
        KEY, API["canonical"](body), hashlib.sha256).hexdigest()}


def reject(action):
    """Count any strict validation refusal."""
    try:
        action()
    except (ValueError, TypeError, OSError):
        return 1
    raise AssertionError("invalid enrollment accepted")


def negative():
    """Reject independent tampering, misbinding and replay freshness failures."""
    count = 0
    for field, value in (
        ("account", "other"), ("pool", "other"), ("source", "copilot.sdk"),
        ("window_minutes", 600), ("provider_index", 2), ("window_index", 1),
    ):
        config, body = fixture()
        body["windows"][0]["binding"][field] = value
        count += reject(lambda: API["verify"](config, signed(body), KEY, NOW))
    for field, value in (
        ("observed_at", NOW - 901), ("observed_at", NOW + 31),
        ("remaining_percent", -1), ("window_minutes", 600),
        ("provider_index", 1), ("window_index", 1),
    ):
        config, body = fixture()
        body["windows"][0]["args"][field] = value
        count += reject(lambda: API["verify"](config, signed(body), KEY, NOW))
    for field, value in (("issued_at", NOW - 121), ("publisher", "other"),
                         ("schema", True), ("issued_at", NOW + 31)):
        config, body = fixture()
        body[field] = value
        count += reject(lambda: API["verify"](config, signed(body), KEY, NOW))
    config, body = fixture()
    packet = signed(body)
    body["windows"][0]["args"]["remaining_percent"] = 99
    count += reject(lambda: API["verify"](config, packet, KEY, NOW))
    count += reject(lambda: API["verify"](config, signed(body), bytes(32), NOW))
    count += reject(lambda: API["verify"](config, signed(body), b"x"*32, NOW))
    config["publishers"]["another"] = deepcopy(config["publishers"]["pc"])
    count += reject(lambda: API["registry"](config))
    return count


def file_tests():
    """Use only private regular temporary files, not actual credentials."""
    count = 0
    with TemporaryDirectory() as folder:
        p = Path(folder) / "key"
        p.write_bytes(b"fixture")
        p.chmod(0o600)
        assert API["private_read"](p, 8) == b"fixture"
        count += reject(lambda: API["private_read"](p, 3))
        p.chmod(0o644)
        count += reject(lambda: API["private_read"](p, 8))
        p.chmod(0o600)
        link = p.with_name("link")
        link.symlink_to(p)
        count += reject(lambda: API["private_read"](link, 8))
    count += reject(lambda: API["decode"](b'{"a":1,"a":2}'))
    count += reject(lambda: API["decode"](b'{"a":NaN}'))
    return count


def main():
    """Run synthetic tests, never read accounts nor send a panel action."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    config, body = fixture()
    rows = API["verify"](config, signed(body), KEY, NOW)
    assert rows == [body["windows"][0]["args"]]
    assert rows[0]["observed_at"] == NOW - 60
    assert "local-alias" not in str(rows)
    logger.info("AI466_ENROLLMENT_NATIVE=PASS negative={} network=0",
                negative() + file_tests())


if __name__ == "__main__":
    main()
