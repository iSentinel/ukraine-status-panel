#!/usr/bin/env python3
"""Verify that Shelly live qualification returns failure without live data.

All cases use disposable JSON snapshots. No ESP32, network or Shelly access.
"""

import argparse
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/shelly-production-readback.py"


def fake_probe(probe_class, folder, name, require_live):
    """Construct a readback writer without a network connection."""
    args = SimpleNamespace(
        output=folder / f"{name}.json",
        require_live=require_live,
    )
    return probe_class(args)


def verify():
    """Check four explicit exit-policy cases and evidence persistence."""
    probe_class = runpy.run_path(str(SCRIPT))["ReadOnlyShellyProbe"]
    with TemporaryDirectory(prefix="usp-shelly-live-flag-") as directory:
        folder = Path(directory)
        failed = {
            "qualified": False,
            "reason": "SHELLY_NOT_CONNECTED",
            "version": "0.115.415-dev",
        }
        normal = fake_probe(probe_class, folder, "collect", False)
        normal.save(failed)
        assert json.loads(normal.args.output.read_text()) == failed
        strict = fake_probe(probe_class, folder, "strict", True)
        try:
            strict.save(failed)
        except RuntimeError as error:
            assert "SHELLY_NOT_CONNECTED" in str(error)
        else:
            raise AssertionError("Offline hardware was incorrectly qualified")
        assert json.loads(strict.args.output.read_text()) == failed
        valid = fake_probe(probe_class, folder, "live", True)
        valid.save({"qualified": True, "reason": "VALID_LIVE_SAMPLE"})
        mismatch = fake_probe(probe_class, folder, "endpoint", True)
        try:
            mismatch.save({
                "qualified": False,
                "reason": "SHELLY_ENDPOINT_MISMATCH",
            })
        except RuntimeError as error:
            assert "SHELLY_ENDPOINT_MISMATCH" in str(error)
        else:
            raise AssertionError("Wrong Shelly endpoint was accepted")
    return 4


def verify_cli():
    """Ensure a failed strict command exits two, without a traceback."""
    main_function = runpy.run_path(str(SCRIPT))["main"]

    async def failing():
        raise RuntimeError("SHELLY_NOT_CONNECTED")

    async def succeeding():
        return None

    namespace = main_function.__globals__
    for runner, expected in ((failing, 2), (succeeding, 0)):
        fake = SimpleNamespace(run=runner)
        replacement = {
            "arguments": lambda: None,
            "ReadOnlyShellyProbe": lambda _args: fake,
        }
        with patch.dict(namespace, replacement):
            try:
                main_function()
                actual = 0
            except SystemExit as error:
                actual = error.code
            assert actual == expected, (actual, expected)
    return 2


def main():
    """Run all cases with standard help and distinct failure exit status."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    total = verify() + verify_cli()
    logger.info("SHELLY_REQUIRE_LIVE_NATIVE=PASS cases={}", total)


if __name__ == "__main__":
    main()
