#!/usr/bin/env python3
"""Test the extended read-only capture's guards without panel contact."""

import argparse
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(ROOT / "scripts/lcd-471-long-readonly.py"))
CONFIG = ROOT / "firmware/ukraine-status-panel-ai-hidden-preview-0.115.471-dev.yaml"


def execute(*additional, output=None):
    """Validate input arguments locally and never execute observe."""
    result = ["--address", "192.0.2.209", "--config", str(CONFIG),
              "--expected-version", "0.115.471-dev",
              "--output", str(output)]
    return SCRIPT["arguments"]([*result, *additional])


def rejects(*args, output):
    """Require a controlled argument error."""
    try:
        execute(*args, output=output)
    except SystemExit as error:
        assert error.code == 2
        return
    raise AssertionError("Unsafe extended capture accepted")


def check():
    """Cover one allowed profile and six unsafe variants."""
    with TemporaryDirectory(prefix="usp-long-rgb-guard-") as directory:
        folder = Path(directory)
        output = folder / "fresh.jsonl"
        good = execute("--duration", "600", "--interval", "5", output=output)
        assert good.duration == 600 and good.interval == 5
        rejects("--duration", "180", output=output)
        rejects("--duration", "661", output=output)
        rejects("--interval", "20", output=output)
        rejects("--expected-version", "0.115.470-dev", output=output)
        rejects("--address", "127.0.0.1", output=output)
        output.write_text("")
        rejects(output=output)
    logger.info("LCD_LONG471_ARGS_NATIVE=PASS positive=1 negative=6 no_network")


def main():
    """Run only guard tests; provide -h/--help."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check()


if __name__ == "__main__":
    main()
