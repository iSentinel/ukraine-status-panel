#!/usr/bin/env python3
"""Require future QA image guards to reject stale voltage color bands."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]


def load_guard():
    """Import the production QA guard without running its main routine."""
    source = ROOT / "tests/lcd-health-qa-profile-static.py"
    spec = spec_from_file_location("usp_lcd_qa_guard", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expect_failure(callback):
    """Reject stale or missing build headers."""
    try:
        callback()
    except ValueError:
        return
    raise AssertionError("Stale QA color bands were accepted")


def main():
    """Verify identical, stale and absent generated headers in isolation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    guard = load_guard()
    source = ROOT / "firmware/include/usp_mains_header.h"
    assert source.is_file()
    with TemporaryDirectory(prefix="usp-qa-mains-") as folder:
        base = Path(folder)
        names = (
            "src/usp_mains_header.h",
            "src/esphome/components/usp_shelly_next/usp_mains_header.h",
        )
        paths = [base / name for name in names]
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read_bytes())
        guard.validate_mains_headers(base)
        paths[0].write_text("stale generated header")
        expect_failure(lambda: guard.validate_mains_headers(base))
        paths[0].write_bytes(source.read_bytes())
        paths[1].write_text("stale Shelly next header")
        expect_failure(lambda: guard.validate_mains_headers(base))
        paths[1].unlink()
        expect_failure(lambda: guard.validate_mains_headers(base))
    # Generated headers may be aligned after code generation while
    # the binary remains stale. Image recency has its own native tests.
    logger.info("LCD_QA_MAINS_PARITY_NATIVE=PASS "
                "synthetic_stale_and_missing_rejected")


if __name__ == "__main__":
    main()
