#!/usr/bin/env python3
"""Aggregate enrolled AI publisher packets without contacting providers or panel."""

import argparse
import json
import os
from pathlib import Path
import runpy
import stat
import time

from loguru import logger

COL = runpy.run_path(str(Path(__file__).with_name("ai-quota470-collector.py")))
API = COL["API"]
require = API["require"]


def private_directory(path):
    """Require an owner-only, ordinary input directory."""
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0, "private directory")


def load_keys(directory, enrolled):
    """Require all enrolled publisher keys to be distinct and valid."""
    keys = {}
    for name in enrolled:
        key = bytes.fromhex(API["private_read"](
            directory / (name + ".key"), 128).decode("ascii").strip())
        API["check_key"](key)
        require(key not in keys.values(), "duplicate publisher keys")
        keys[name] = key
    return keys


def publisher_status(config, name, bindings, key, directory, now):
    """Treat missing or invalid packet as unavailable for its own slots."""
    try:
        raw = API["private_read"](directory / (name + ".json"), 32768)
        packet = API["decode"](raw)
        require(isinstance(packet, dict), "packet")
    except FileNotFoundError:
        packet = None
    except (OSError, ValueError, TypeError, OverflowError):
        packet = {}
    report = COL["status"](config, name, bindings, key, packet, now)
    rows = report["windows"]
    for row in rows:
        if row["state"] == "verified":
            row["valid_until"] = report["valid_until"]
    return rows


def aggregate(registry, directory, now):
    """Read each enrolled publisher once; return all eight explicit slots."""
    require(API["SENDER"]["integer"](now, 1, 2147483647), "clock")
    private_directory(directory)
    config = API["decode"](API["private_read"](registry, 32768))
    enrolled = API["registry"](config)
    keys = load_keys(directory, enrolled)
    rows = {}
    for name, bindings in enrolled.items():
        for row in publisher_status(config, name, bindings, keys[name],
                                    directory, now):
            slot = (row["provider_index"], row["window_index"])
            require(slot not in rows, "duplicate physical slot")
            rows[slot] = row
    windows = [rows.get((p, w), {"provider_index": p, "window_index": w,
                                "state": "not_enrolled"})
               for p in range(4) for w in range(2)]
    return {"schema": 1, "scope": "all_enrolled_publishers", "windows": windows,
            "generated_at": now, "panel_delivery": "not_checked",
            "provider_authentication": "not_checked"}


def main():
    """Create a private aggregate report; no HTTP listener or panel writes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--publisher-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = aggregate(args.registry, args.publisher_dir, int(time.time()))
        COL["private_output"](args.output, report)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        logger.error("AI_AGGREGATE=FAIL; network=0")
        return 1
    logger.info("AI_AGGREGATE=PASS slots=8 network=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
