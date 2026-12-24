#!/usr/bin/env python3
"""Require the embedded JS to be reproducibly built from the readable source."""
import argparse
from pathlib import Path
import subprocess
import sys

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/webui/usp-web-ui.src.js"
RUNTIME = ROOT / "firmware/webui/usp-web-ui.js"


def main() -> int:
    """Verify source/runtime equality without rebuilding the asset."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    if not SOURCE.exists():
        raise AssertionError("readable Web UI source missing")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/build-web-ui.py"), "--check"],
        check=True, timeout=60,
    )
    if SOURCE.stat().st_size <= RUNTIME.stat().st_size:
        raise AssertionError("compact runtime did not reduce source size")
    logger.info("WEB_UI_BUILD_STATIC=PASS source={} runtime={}",
                SOURCE.stat().st_size, RUNTIME.stat().st_size)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (AssertionError, OSError, subprocess.SubprocessError):
        logger.error("WEB_UI_BUILD_STATIC=FAIL source_or_build_check")
        raise SystemExit(1)
