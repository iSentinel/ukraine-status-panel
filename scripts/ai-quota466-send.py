#!/usr/bin/env python3
"""Validate quota arguments and optionally publish to an enrolled .466 panel."""

import argparse
import asyncio
import base64
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import time

from loguru import logger


VERSION = "0.115.466-dev"
ARG_TYPES = {
    "provider_index": 1, "window_index": 1, "remaining_percent": 2,
    "observed_at": 1, "reset_at": 1, "window_minutes": 1,
}


def require(condition, reason):
    """Reject unsupported data without disclosing raw values."""
    if not condition:
        raise ValueError(reason)


def integer(value, low, high):
    """Check signed integer fields, excluding booleans."""
    return type(value) is int and low <= value <= high


def validate_row(row, now):
    """Check the complete .466 action argument contract."""
    require(isinstance(row, dict) and set(row) == set(ARG_TYPES), "fields")
    require(integer(row["provider_index"], 0, 3), "provider")
    require(integer(row["window_index"], 0, 1), "slot")
    remaining = row["remaining_percent"]
    require(type(remaining) in (float, int) and 0 <= remaining <= 100
            and math.isfinite(remaining), "percentage")
    observed, reset = row["observed_at"], row["reset_at"]
    duration = row["window_minutes"]
    require(integer(observed, 1, 2147483647)
            and now - 900 <= observed <= now + 30, "observation")
    require(integer(reset, 0, 2147483647), "reset")
    require(integer(duration, 1, 527040), "duration")
    require(reset == 0 or observed <= reset <= observed + duration * 60 + 300,
            "reset horizon")
    require(reset == 0 or reset > now, "reset elapsed")


def validate_rows(rows, now):
    """Reject duplicate slots and partial validation before any network call."""
    require(isinstance(rows, list) and 1 <= len(rows) <= 8, "window count")
    require(integer(now, 1, 2147483647), "clock")
    seen = set()
    for row in rows:
        validate_row(row, now)
        key = (row["provider_index"], row["window_index"])
        require(key not in seen, "duplicate slot")
        seen.add(key)
    return rows


def unique_object(pairs):
    """Reject ambiguous duplicate JSON keys rather than last-key-wins."""
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate key")
        result[key] = value
    return result


def load_rows(path, now):
    """Read a bounded regular argument file with strict JSON object parsing."""
    with path.open("rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "file type")
        raw = stream.read(16385)
    require(len(raw) <= 16384, "input size")
    return validate_rows(json.loads(raw, object_pairs_hook=unique_object), now)


def mac(value):
    """Normalize the explicitly enrolled device MAC."""
    value = value.replace(":", "").replace("-", "").lower()
    require(re.fullmatch(r"[0-9a-f]{12}", value) is not None
            and value not in ("0" * 12, "f" * 12), "device MAC")
    return value


def address(value):
    """Limit the initial sender to an explicitly selected LAN IP."""
    ip = ipaddress.ip_address(value)
    require(ip.version == 4 and any(ip in ipaddress.ip_network(net) for net in
            ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")), "LAN IP")
    return str(ip)


def load_psk(path):
    """Read a dedicated private key file, never provider credential stores."""
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode), "key file type")
        if os.name == "posix":
            require(info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
                    "key file permissions")
        raw = stream.read(257)
    require(len(raw) <= 256, "key length")
    key = raw.decode("ascii").strip()
    require(len(base64.b64decode(key, validate=True)) == 32, "key format")
    return key


async def verify_action(client, target_mac, target_name):
    """Verify exact version, enrolled identity and argument types."""
    info = await client.device_info()
    require(info.project_version == VERSION, "firmware version")
    require(info.name == target_name and mac(info.mac_address) == target_mac,
            "device identity")
    _, services = await client.list_entities_services()
    matches = [s for s in services if s.name == "ai_quota_window"]
    require(len(matches) == 1, "action availability")
    action = matches[0]
    found = {arg.name: int(arg.type) for arg in action.args}
    require(len(action.args) == len(found) and found == ARG_TYPES,
            "action schema")
    return action


async def publish(client, rows, target_mac, target_name, clock=time.time):
    """Send once; stop on uncertain delivery, never automatically repeat."""
    validate_rows(rows, int(clock()))
    sent = 0
    try:
        await asyncio.wait_for(client.connect(login=True), 12)
        action = await asyncio.wait_for(
            verify_action(client, target_mac, target_name), 12)
        validate_rows(rows, int(clock()))
        for row in rows:
            validate_row(row, int(clock()))
            await asyncio.wait_for(client.execute_service(action, row), 8)
            sent += 1
        return sent
    finally:
        try:
            await asyncio.wait_for(client.disconnect(), 5)
        except Exception:
            logger.warning("Native API disconnect not confirmed")


def arguments():
    """Use dry-run by default; require explicit target enrollment for apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--address")
    parser.add_argument("--device-mac")
    parser.add_argument("--device-name", default="ukraine-status-panel")
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    if args.apply and not all((args.address, args.device_mac, args.key_file)):
        parser.error("--apply requires --address, --device-mac and --key-file")
    return args


def main():
    """Do not read credentials or establish a connection during dry-run."""
    args = arguments()
    try:
        rows = load_rows(args.input, int(time.time()))
        if not args.apply:
            logger.info("AI466_SEND=DRY_RUN_PASS windows={} network=0", len(rows))
            return 0
        ip = address(args.address)
        target_mac = mac(args.device_mac)
        from aioesphomeapi import APIClient
        client = APIClient(ip, 6053, noise_psk=load_psk(args.key_file))
        sent = asyncio.run(publish(client, rows, target_mac, args.device_name))
    except Exception:
        logger.error("AI466_SEND=FAIL_OR_UNCERTAIN; do not retry automatically")
        return 1
    logger.info("AI466_SEND=DISPATCHED_UNCONFIRMED windows={}", sent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
