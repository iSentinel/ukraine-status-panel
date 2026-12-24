#!/usr/bin/env python3
"""Verify .468 exact source AI action parity and offline sender compatibility."""

import argparse
import asyncio
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger
import yaml

ROOT = Path(__file__).resolve().parents[2]
API = runpy.run_path(str(ROOT / "scripts/ai-quota468-publish.py"))
FAKE = runpy.run_path(str(ROOT / "tests/review466/sender.py"))
OLD = ROOT / "firmware/ukraine-status-panel-ai-quota-rv08-preview-0.115.467-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-ai-quota-rv10-preview-0.115.468-dev.yaml"


def contract(path):
    """Extract the actual service, store include and display page."""
    data = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    api = data["api"]
    matches = [a for a in api["actions"] if a["action"] == "ai_quota_window"]
    assert len(matches) == 1
    page = next(p for p in data["lvgl"][0]["pages"] if p["id"] == "page_ai_quota466")
    includes = [v for v in data["esphome"]["includes"] if "usp_ai_quota466.h" in v]
    assert len(includes) == 1
    return matches[0], includes, page


async def transport():
    """Exercise exact version matching and replay across firmware versions."""
    now, mac, name = (FAKE[k] for k in ("NOW", "MAC", "NAME"))
    row, client = FAKE["row"], FAKE["Client"]
    with TemporaryDirectory() as directory:
        with API["ledger"](Path(directory)) as db:
            for version in API["VERSIONS"]:
                candidate = client(version=version)
                args = [row(observed_at=now - 30 + API["VERSIONS"].index(version))]
                assert await API["dispatch"](candidate, args, now+120, db,
                    (version, mac, name), lambda: now) == 1
                assert candidate.calls == args and candidate.closed
            wrong = [("0.115.468-dev", "0.115.467-dev"),
                     ("0.115.467-dev", "0.115.468-dev"),
                     ("0.115.468-dev", "0.115.441-dev"),
                     ("0.115.469-dev", "0.115.469-dev")]
            for expected, actual in wrong:
                candidate = client(version=actual)
                try:
                    await API["dispatch"](candidate, [row(observed_at=now)], now+120,
                        db, (expected, mac, name), lambda: now)
                except ValueError:
                    assert not candidate.calls
                else:
                    raise AssertionError("version mismatch permitted")
            candidate = client(version="0.115.468-dev")
            try:
                await API["dispatch"](candidate, [row(observed_at=now-28)], now+120,
                    db, ("0.115.468-dev", mac, name), lambda: now)
            except ValueError:
                assert not candidate.calls
            else:
                raise AssertionError("replay allowed")


def main():
    """Check only the source contract and mocked service calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    prior, current = contract(OLD), contract(NEW)
    assert prior == current
    types = {"int": 1, "float": 2}
    assert {k: types[v] for k, v in current[0]["variables"].items()} == API["SENDER"]["ARG_TYPES"]
    asyncio.run(transport())
    logger.info("AI468_PUBLISH_COMPAT=PASS versions=3 negative=5 source_contract=identical network=0")


if __name__ == "__main__":
    main()
