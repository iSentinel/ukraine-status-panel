#!/usr/bin/env python3
"""Verify locally enrolled AI publishers and project signed quota envelopes."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import runpy
import stat
import time

from loguru import logger

SENDER = runpy.run_path(str(Path(__file__).with_name("ai-quota466-send.py")))
require = SENDER["require"]
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
SOURCES = {
    0: {"codex.app-server"},
    1: {"claude.status-line"},
    2: {"antigravity.status-line"},
    3: {"copilot.sdk", "copilot.billing"},
}
BINDING = {"provider_index", "window_index", "account", "pool",
           "source", "window_minutes"}


def identifier(value):
    """Use bounded local aliases rather than emails or provider credentials."""
    return isinstance(value, str) and ID.fullmatch(value) is not None


def private_read(path, limit):
    """Bound local trusted files and reject symlinks, FIFO and loose permissions."""
    flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(stream.fileno())
        require(stat.S_ISREG(meta.st_mode), "file type")
        if os.name == "posix":
            require(meta.st_uid == os.getuid() and not meta.st_mode & 0o077,
                    "private file permissions")
        raw = stream.read(limit + 1)
        require(len(raw) <= limit, "file limit")
        return raw


def decode(raw):
    """Reject duplicate object keys, nonfinite constants and invalid UTF-8."""
    def reject_constant(_value):
        raise ValueError("nonfinite JSON")
    return json.loads(raw, object_pairs_hook=SENDER["unique_object"],
                      parse_constant=reject_constant)


def binding_key(row):
    """Check enrollment metadata and return its physical display slot."""
    require(isinstance(row, dict) and set(row) == BINDING, "binding fields")
    p, w = row["provider_index"], row["window_index"]
    require(type(p) is int and p in SOURCES and type(w) is int
            and w in (0, 1), "slot")
    require(identifier(row["account"]) and identifier(row["pool"]), "alias")
    require(isinstance(row["source"], str)
            and row["source"] in SOURCES[p], "provider/source")
    require(SENDER["integer"](row["window_minutes"], 1, 527040), "period")
    return p, w


def registry(config):
    """Require one publisher per slot and one account per provider card."""
    require(isinstance(config, dict) and set(config) == {"schema", "publishers"}
            and type(config["schema"]) is int and config["schema"] == 1,
            "registry")
    publishers = config["publishers"]
    require(isinstance(publishers, dict) and 1 <= len(publishers) <= 8,
            "publishers")
    slots, accounts, pools, result = set(), {}, set(), {}
    for name, bindings in publishers.items():
        require(identifier(name) and isinstance(bindings, list)
                and 1 <= len(bindings) <= 8, "publisher")
        result[name] = {}
        for row in bindings:
            key = binding_key(row)
            require(key not in slots, "slot already enrolled")
            slots.add(key)
            p = key[0]
            require(accounts.setdefault(p, row["account"]) == row["account"],
                    "mixed accounts on card")
            pool = (p, row["account"], row["pool"], row["window_minutes"])
            require(pool not in pools, "duplicate quota pool window")
            pools.add(pool)
            result[name][key] = row
    return result


def canonical(value):
    """Define stable UTF-8 signing bytes, excluding the signature itself."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def check_key(key):
    """Require a nonzero 256-bit publisher key distinct from the panel PSK."""
    require(isinstance(key, bytes) and len(key) == 32
            and key != bytes(32), "publisher key")


def verify(config, packet, key, now):
    """Authenticate the local publisher, then enforce enrolled observation shape."""
    enrolled = registry(config)
    check_key(key)
    require(isinstance(packet, dict) and set(packet) == {"payload", "hmac"},
            "envelope")
    body = packet["payload"]
    require(isinstance(body, dict) and set(body) == {
        "schema", "publisher", "issued_at", "windows"}, "payload")
    signature = packet["hmac"]
    require(isinstance(signature, str) and re.fullmatch(r"[0-9a-f]{64}",
            signature) is not None, "signature format")
    expected = hmac.new(key, canonical(body), hashlib.sha256).hexdigest()
    require(hmac.compare_digest(signature, expected), "signature")
    require(type(body["schema"]) is int and body["schema"] == 1, "schema")
    name = body["publisher"]
    require(identifier(name) and name in enrolled, "publisher not enrolled")
    issued = body["issued_at"]
    require(SENDER["integer"](issued, 1, 2147483647)
            and now - 120 <= issued <= now + 30, "envelope freshness")
    windows = body["windows"]
    require(isinstance(windows, list) and 1 <= len(windows) <= 8, "windows")
    rows = []
    for item in windows:
        require(isinstance(item, dict) and set(item) == {"binding", "args"},
                "window")
        binding = item["binding"]
        slot = binding_key(binding)
        require(enrolled[name].get(slot) == binding, "binding mismatch")
        row = item["args"]
        SENDER["validate_row"](row, now)
        require(all(row[k] == binding[k] for k in
                    ("provider_index", "window_index", "window_minutes")),
                "argument binding")
        require(row["observed_at"] <= issued + 30, "observation after issue")
        rows.append(row)
    return SENDER["validate_rows"](rows, now)


def main():
    """Verify only; create a private numeric file, never publish or log secrets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = decode(private_read(args.registry, 32768))
        packet = decode(private_read(args.packet, 32768))
        require(packet["payload"]["publisher"] == args.publisher,
                "selected publisher mismatch")
        key = bytes.fromhex(private_read(args.key_file, 128).decode().strip())
        rows = verify(config, packet, key, int(time.time()))
        fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(rows, stream, indent=2)
            stream.write("\n")
    except (ValueError, TypeError, OSError, KeyError, OverflowError):
        logger.error("AI466_ENROLLMENT=FAIL; network=0")
        return 1
    logger.info("AI466_ENROLLMENT=PASS windows={} network=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
