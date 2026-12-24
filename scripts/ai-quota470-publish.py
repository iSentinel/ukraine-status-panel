#!/usr/bin/env python3
"""Verify enrolled AI observations and optionally dispatch once to a pinned panel."""

import argparse
import asyncio
import base64
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import runpy
import sqlite3
import stat
import time

from loguru import logger

ENROLL = runpy.run_path(str(Path(__file__).with_name("ai-quota466-enrollment.py")))
SENDER = ENROLL["SENDER"]
require = ENROLL["require"]
VERSIONS = ("0.115.466-dev", "0.115.467-dev", "0.115.468-dev", "0.115.469-dev", "0.115.470-dev")


def verified_input(registry, packet, publisher, key_file, now):
    """Verify the whole envelope before any panel network interaction."""
    config = ENROLL["decode"](ENROLL["private_read"](registry, 32768))
    envelope = ENROLL["decode"](ENROLL["private_read"](packet, 32768))
    require(envelope["payload"]["publisher"] == publisher, "publisher")
    key = bytes.fromhex(ENROLL["private_read"](key_file, 128).decode().strip())
    rows = ENROLL["verify"](config, envelope, key, now)
    expires = min(envelope["payload"]["issued_at"] + 120,
                  min(row["observed_at"] + 900 for row in rows))
    return rows, expires, key



@contextmanager
def ledger(directory):
    """Require a pre-created, owner-only directory; serialize all publishers."""
    info = directory.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0, "ledger directory")
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(directory / "publish.lock", flags, 0o600)
    try:
        meta = os.fstat(fd)
        require(stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid()
                and meta.st_mode & 0o077 == 0, "ledger lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = directory / "highwater.sqlite3"
        if path.exists() or path.is_symlink():
            meta = path.lstat()
            require(stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid()
                    and meta.st_mode & 0o077 == 0, "ledger file")
        db = sqlite3.connect(path, timeout=2)
        try:
            os.chmod(path, 0o600)
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS highwater "
                       "(panel TEXT, provider INTEGER, slot INTEGER, "
                       "observed INTEGER NOT NULL, "
                       "PRIMARY KEY(panel, provider, slot))")
            db.commit()
            yield db
        finally:
            db.close()
    finally:
        os.close(fd)


def reserve(db, panel, rows):
    """Commit all high-water marks before first send, even if delivery fails."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            key = (panel, row["provider_index"], row["window_index"])
            previous = db.execute(
                "SELECT observed FROM highwater WHERE panel=? AND provider=? "
                "AND slot=?", key).fetchone()
            require(previous is None or row["observed_at"] > previous[0],
                    "replay or out of order observation")
        for row in rows:
            db.execute("INSERT INTO highwater VALUES (?, ?, ?, ?) "
                       "ON CONFLICT(panel,provider,slot) DO UPDATE SET "
                       "observed=excluded.observed",
                       (panel, row["provider_index"], row["window_index"],
                        row["observed_at"]))


async def action_for(client, version, target_mac, target_name):
    """Require the selected exact build and unchanged numeric service schema."""
    require(version in VERSIONS, "unsupported version")
    info = await client.device_info()
    require(info.project_version == version
            and info.name == target_name
            and SENDER["mac"](info.mac_address) == target_mac, "device identity")
    _, services = await client.list_entities_services()
    matches = [s for s in services if s.name == "ai_quota_window"]
    require(len(matches) == 1, "action")
    action = matches[0]
    fields = {arg.name: int(arg.type) for arg in action.args}
    require(len(fields) == len(action.args) and fields == SENDER["ARG_TYPES"],
            "action schema")
    return action


async def dispatch(client, rows, expires, db, target, clock=time.time):
    """Check identity, reserve, send once, and stop on uncertain delivery."""
    version, mac, name = target
    require(int(clock()) <= expires, "expired envelope")
    SENDER["validate_rows"](rows, int(clock()))
    try:
        await asyncio.wait_for(client.connect(login=True), 12)
        action = await asyncio.wait_for(action_for(client, version, mac, name), 12)
        require(int(clock()) <= expires, "expired envelope")
        SENDER["validate_rows"](rows, int(clock()))
        reserve(db, mac, rows)
        for row in rows:
            require(int(clock()) <= expires, "expired envelope")
            SENDER["validate_row"](row, int(clock()))
            await asyncio.wait_for(client.execute_service(action, row), 8)
        return len(rows)
    finally:
        try:
            await asyncio.wait_for(client.disconnect(), 5)
        except Exception:
            logger.warning("Disconnect not confirmed")


def arguments():
    """Dry-run requires no panel credentials or persistent ledger."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("registry", "packet", "publisher-key"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--version", choices=VERSIONS, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--address")
    parser.add_argument("--device-mac")
    parser.add_argument("--device-name", default="ukraine-status-panel")
    parser.add_argument("--panel-key", type=Path)
    parser.add_argument("--ledger-dir", type=Path)
    args = parser.parse_args()
    if args.apply and not all((args.address, args.device_mac,
                               args.panel_key, args.ledger_dir)):
        parser.error("--apply requires address, device-mac, panel-key, ledger-dir")
    return args


def main():
    """Use an explicit apply and never claim physical acceptance from dispatch."""
    args = arguments()
    try:
        rows, expires, publisher_key = verified_input(
            args.registry, args.packet, args.publisher, args.publisher_key,
            int(time.time()))
        if not args.apply:
            logger.info("AI470_PUBLISH=DRY_RUN_PASS windows={} network=0", len(rows))
            return 0
        ip = SENDER["address"](args.address)
        mac = SENDER["mac"](args.device_mac)
        key = ENROLL["private_read"](args.panel_key, 256).decode("ascii").strip()
        decoded = base64.b64decode(key, validate=True)
        require(len(decoded) == 32 and decoded != bytes(32)
                and decoded != publisher_key, "panel key separation")
        from aioesphomeapi import APIClient
        with ledger(args.ledger_dir) as db:
            client = APIClient(ip, 6053, noise_psk=key)
            count = asyncio.run(dispatch(client, rows, expires, db,
                                        (args.version, mac, args.device_name)))
    except Exception:
        logger.error("AI470_PUBLISH=FAIL_OR_UNCERTAIN; no automatic retry")
        return 1
    logger.info("AI470_PUBLISH=DISPATCHED_UNCONFIRMED windows={}", count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
