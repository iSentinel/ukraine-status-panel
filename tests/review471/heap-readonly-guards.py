#!/usr/bin/env python3
"""Synthetic CLI guards for the .471 internal heap observer, no network."""

import argparse
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(ROOT / "scripts/panel-471-heap-readonly.py"))
CONFIG = ROOT / "firmware/ukraine-status-panel-ai-hidden-preview-0.115.471-dev.yaml"


def call(*extra, output):
    """Only parse local arguments, never invoke the network observer."""
    argv = ["--address", "192.0.2.209", "--config", str(CONFIG),
            "--expected-version", "0.115.471-dev", "--output", str(output)]
    return SCRIPT["arguments"]([*argv, *extra])


def rejects(*extra, output):
    """Reject invalid read-only configuration."""
    try:
        call(*extra, output=output)
    except SystemExit as error:
        assert error.code == 2
        return
    raise AssertionError("Unsafe heap capture allowed")


def main():
    """Verify no device contact and safe default conditions."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    with TemporaryDirectory(prefix="usp-heap-guard-") as temp:
        output = Path(temp) / "new.jsonl"
        assert call(output=output).duration == 45
        rejects("--duration", "600", output=output)
        rejects("--interval", "10", output=output)
        rejects("--expected-version", "0.115.470-dev", output=output)
        rejects("--address", "localhost", output=output)
        output.write_text("")
        rejects(output=output)
    logger.info("HEAP471_NATIVE=PASS positive=1 negative=5 no_device")


if __name__ == "__main__":
    main()
