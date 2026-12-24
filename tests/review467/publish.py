#!/usr/bin/env python3
"""Offline signed-publisher ledger and exact device compatibility checks."""

import argparse
import asyncio
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota467-publish.py"))
FAKE = runpy.run_path(str(ROOT / "tests/review466/sender.py"))
NOW = FAKE["NOW"]
MAC, NAME = FAKE["MAC"], FAKE["NAME"]
row, Client = FAKE["row"], FAKE["Client"]


async def try_send(db, client, rows, version="0.115.467-dev", expires=NOW+120):
    """Use only the fake transport and a fixed test clock."""
    return await API["dispatch"](client, rows, expires, db,
                                 (version, MAC, NAME), lambda: NOW)


async def rejected(db, client, rows, **kwargs):
    """Assert failed verification caused no service call."""
    try:
        await try_send(db, client, rows, **kwargs)
    except (ValueError, TypeError):
        assert client.calls == []
        return 1
    raise AssertionError("unexpected send")


async def scenarios(folder):
    """Exercise identity, persistent replay, and fail-closed uncertainty."""
    count = 0
    with API["ledger"](folder) as db:
        for client in (Client(version="0.115.441-dev"),
                       Client(version="0.115.466-dev"),
                       Client(version="0.115.467-dev", mac="021122334456"),
                       Client(version="0.115.467-dev", service="wrong"),
                       Client(version="0.115.467-dev", schema={})):
            count += await rejected(db, client, [row()])
        count += await rejected(db, Client(version="0.115.467-dev"), [row()],
                                expires=NOW-1)
        c = Client(version="0.115.467-dev")
        assert await try_send(db, c, [row()]) == 1 and c.closed
        assert len(c.calls) == 1
    with API["ledger"](folder) as db:
        for stamp in (NOW-30, NOW-31):
            count += await rejected(db, Client(version="0.115.467-dev"),
                                    [row(observed_at=stamp)])
        c = Client(version="0.115.466-dev")
        assert await try_send(db, c, [row(observed_at=NOW-20)],
                              version="0.115.466-dev") == 1
        c = Client(version="0.115.467-dev", fail=True)
        try:
            await try_send(db, c, [row(observed_at=NOW-10),
                                   row(window_index=1)])
        except TimeoutError:
            assert len(c.calls) == 1 and c.closed
            count += 1
        else:
            raise AssertionError("uncertain send passed")
    with API["ledger"](folder) as db:
        count += await rejected(db, Client(version="0.115.467-dev"),
                                [row(observed_at=NOW-10)])
        count += await rejected(db, Client(version="0.115.467-dev"),
                                [row(window_index=1)])
        c = Client(version="0.115.467-dev")
        assert await try_send(db, c, [row(observed_at=NOW)]) == 1
    return count


def main():
    """Prove no implicit retry after restart or transport failure."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        count = asyncio.run(scenarios(folder))
        assert (folder/"highwater.sqlite3").stat().st_mode & 0o777 == 0o600
        with API["ledger"](folder):
            try:
                with API["ledger"](folder):
                    raise AssertionError("parallel lock unexpectedly acquired")
            except BlockingIOError:
                count += 1
    logger.info("AI467_SIGNED_PUBLISH=PASS negative={} network=0", count)


if __name__ == "__main__":
    main()
