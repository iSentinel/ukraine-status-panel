#!/usr/bin/env python3
"""Keep the future Tryvoha contract disconnected until real API approval."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def assert_disabled():
    """Reject accidental inclusion of future-only code in production."""
    future = ROOT / "tests/future/tryvoha_bounded_contract.h"
    guide = ROOT / "tests/future/README.md"
    assert future.is_file() and guide.is_file()
    assert "confirmed_clear" in future.read_text()
    for relpath in (
        "firmware/ukraine-status-panel.yaml",
        "include/usp_alert_source_policy.h",
        "components/usp_neptun/neptun_alert_parser.cpp",
    ):
        source = (ROOT / relpath).read_text()
        assert "tryvoha_bounded_contract.h" not in source, relpath
        assert "usp_future_tryvoha" not in source, relpath
    assert "No network" in guide.read_text()


def main():
    """Run a static NO_GO gate without live API, firmware or device access."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    assert_disabled()
    logger.info(
        "TRYVOHA_RUNTIME_READINESS=NO_GO missing_verified_live_schema "
        "not_integrated=PASS source_only=True"
    )


if __name__ == "__main__":
    main()
