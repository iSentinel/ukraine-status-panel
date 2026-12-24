#!/usr/bin/env python3
"""Opt-in local Codex quota capture; no login, model invocation or panel write."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import runpy
import time

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROJECT = runpy.run_path(str(ROOT / "scripts/ai-quota466-project.py"))
ENROLL = runpy.run_path(str(ROOT / "scripts/ai-quota466-enrollment.py"))
LIMIT = 128 * 1024


async def send(process, message):
    """Send only caller-constructed RPC requests."""
    process.stdin.write(json.dumps(message, allow_nan=False).encode() + b"\n")
    await process.stdin.drain()


async def response(process, request_id):
    """Accept one matched response, reject callbacks and bound notifications."""
    for _ in range(64):
        raw = await process.stdout.readline()
        if not raw or len(raw) > LIMIT:
            raise ValueError("response length or EOF")
        data = ENROLL["decode"](raw)
        if not isinstance(data, dict):
            raise ValueError("not a message")
        if "id" not in data and isinstance(data.get("method"), str):
            continue
        if (type(data.get("id")) is not int or data["id"] != request_id
                or "method" in data or "error" in data
                or not isinstance(data.get("result"), dict)):
            raise ValueError("unexpected response")
        return data
    raise ValueError("notification budget exceeded")


async def query(process, pool):
    """Use the documented stable initialize and single read RPC."""
    await send(process, {"id": 1, "method": "initialize", "params": {
        "clientInfo": {"name": "usp_quota", "title": "Ukraine Status Panel",
                       "version": "0.1.0"}}})
    await response(process, 1)
    await send(process, {"method": "initialized"})
    started = int(time.time())
    await send(process, {"id": 2, "method": "account/rateLimits/read"})
    raw = await response(process, 2)
    now = int(time.time())
    return PROJECT["project"](raw, "codex", started, now, pool)


async def stop(process):
    """Reap the process started by this invocation, never a shared server."""
    if process.stdin:
        process.stdin.close()
    try:
        await asyncio.wait_for(process.wait(), 1)
    except asyncio.TimeoutError:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), 2)
        except asyncio.TimeoutError:
            process.kill()
            await asyncio.wait_for(process.wait(), 2)


async def capture(executable, pool, timeout):
    """Start only an explicit trusted local executable and discard raw logs."""
    proc = await asyncio.create_subprocess_exec(
        str(executable), "app-server", "--listen", "stdio://",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=LIMIT)
    try:
        return await asyncio.wait_for(query(proc, pool), timeout)
    finally:
        await stop(proc)


def main():
    """Require opt-in and an exclusive private destination."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--read-provider", action="store_true")
    args = parser.parse_args()
    if not args.read_provider:
        parser.error("explicit --read-provider required")
    if not args.codex.is_absolute() or not 1 <= args.timeout <= 30:
        parser.error("absolute trusted executable and timeout 1..30 required")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must be new")
    try:
        rows = asyncio.run(capture(args.codex, args.pool, args.timeout))
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(rows, stream, allow_nan=False, indent=2)
            stream.write("\n")
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError,
            asyncio.TimeoutError):
        logger.error("CODEX_CAPTURE=FAIL; no panel call or retry")
        return 1
    logger.info("CODEX_CAPTURE=PASS windows={} panel_calls=0", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
