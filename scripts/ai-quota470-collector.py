#!/usr/bin/env python3
"""Prepare enrolled Codex observations and a redacted local UI status."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import runpy
import stat
import time

from loguru import logger

DIR = Path(__file__).resolve().parent
CAP = runpy.run_path(str(DIR / "ai-quota470-codex-capture.py"))
SEAL = runpy.run_path(str(DIR / "ai-quota466-envelope.py"))
API = SEAL["API"]
require = API["require"]


def credentials(args):
    """Load bounded private inputs and verify enrollment before capture."""
    config = API["decode"](API["private_read"](args.registry, 32768))
    enrolled = API["registry"](config)
    require(args.publisher in enrolled, "publisher")
    key = bytes.fromhex(API["private_read"](args.key_file, 128).decode().strip())
    API["check_key"](key)
    return config, enrolled[args.publisher], key


def private_output(path, value):
    """Write only to an exclusive file in a private trusted directory."""
    meta = path.parent.lstat()
    require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == os.getuid()
            and meta.st_mode & 0o077 == 0, "output directory")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(value, stream, allow_nan=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def codex_binding(bindings, pool):
    """Require a dedicated single-source, single-pool Codex publisher."""
    require(bool(bindings) and all(
        slot[0] == 0 and row["source"] == "codex.app-server"
        and row["pool"] == pool for slot, row in bindings.items()),
        "Codex enrollment scope")


async def collect(args, config, bindings, key):
    """Capture one explicitly selected enrolled pool and seal in memory."""
    codex_binding(bindings, args.pool)
    require(args.codex.is_absolute() and 1 <= args.timeout <= 30, "capture")
    require(not args.output.exists() and not args.output.is_symlink(),
            "output exists")
    meta = args.output.parent.lstat()
    require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == os.getuid()
            and meta.st_mode & 0o077 == 0, "output directory")
    rows = await CAP["capture"](args.codex, args.pool, args.timeout)
    packet = SEAL["seal"](config, args.publisher, rows, key, int(time.time()))
    private_output(args.output, packet)
    return len(rows)


def status(config, publisher, bindings, key, packet, now):
    """Report verified packet eligibility, never actual delivery or raw secrets."""
    rows = {}
    packet_state = "missing"
    valid_until = None
    if packet is not None:
        try:
            require(packet["payload"]["publisher"] == publisher, "publisher")
            verified = API["verify"](config, packet, key, now)
            rows = {(r["provider_index"], r["window_index"]): r for r in verified}
            valid_until = min(packet["payload"]["issued_at"] + 120,
                              min(r["observed_at"] + 900 for r in verified))
            packet_state = "verified"
        except (ValueError, TypeError, KeyError, OverflowError):
            packet_state = "invalid_or_expired"
    windows = []
    for p, w in sorted(bindings):
        row = rows.get((p, w))
        item = {"provider_index": p, "window_index": w,
                "state": ("verified" if row else packet_state
                          if packet_state != "verified" else "missing")}
        if row:
            item.update(remaining_percent=row["remaining_percent"],
                        age_seconds=max(0, now-row["observed_at"]),
                        reset_at=row["reset_at"], window_minutes=row["window_minutes"])
        windows.append(item)
    return {"schema": 1, "scope": "selected_publisher", "packet_state": packet_state,
            "windows": windows, "panel_delivery": "not_checked",
            "provider_authentication": "not_checked", "generated_at": now,
            "valid_until": valid_until}


def arguments():
    """Require explicit provider reads; status mode is always offline."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("collect-codex", "status"):
        cmd = sub.add_parser(mode)
        for field in ("registry", "key-file", "output"):
            cmd.add_argument("--" + field, type=Path, required=True)
        cmd.add_argument("--publisher", required=True)
        if mode == "collect-codex":
            cmd.add_argument("--codex", type=Path, required=True)
            cmd.add_argument("--pool", required=True)
            cmd.add_argument("--timeout", type=int, default=15)
            cmd.add_argument("--read-provider", action="store_true", required=True)
        else:
            cmd.add_argument("--packet", type=Path)
    return parser.parse_args()


def main():
    """Create a signed envelope or status file, never connect to the panel."""
    args = arguments()
    try:
        config, bindings, key = credentials(args)
        if args.mode == "collect-codex":
            count = asyncio.run(collect(args, config, bindings, key))
            logger.info("AI_COLLECTOR=SEALED windows={} panel_calls=0", count)
        else:
            packet = None
            if args.packet:
                packet = API["decode"](API["private_read"](args.packet, 32768))
            report = status(config, args.publisher, bindings, key, packet, int(time.time()))
            private_output(args.output, report)
            logger.info("AI_COLLECTOR_STATUS={} network=0", report["packet_state"])
    except (ValueError, TypeError, OSError, KeyError, RuntimeError,
            OverflowError, asyncio.TimeoutError):
        logger.error("AI_COLLECTOR=FAIL; no panel call or retry")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
