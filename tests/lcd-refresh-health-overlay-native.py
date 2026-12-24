#!/usr/bin/env python3
"""Fail-closed tests for the future-only LCD LVGL overlay generator."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tests/lcd-refresh-health-overlay-xtensa.py"


def load():
    """Load the actual generator without compiling or touching devices."""
    spec = spec_from_file_location("usp_lcd_overlay", SCRIPT)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def must_reject(call):
    """Reject changed LVGL hooks rather than silently skip QA."""
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Unknown LVGL source was accepted")


def validate_injection(module):
    """Check each insertion remains one-to-one and fails on repeats."""
    header = (module.COMPONENT / module.HEADER).read_text()
    cpp = (module.COMPONENT / module.CPP).read_text()
    changed_h = module.inject_header(header)
    changed_cpp = module.inject_cpp(cpp)
    assert changed_h.count("RefreshHealthCounters refresh_health_") == 1
    assert changed_cpp.count("refresh_health_.observe(sample)") == 1
    assert changed_h.count('include "refresh_health_stage.h"') == 1
    must_reject(lambda: module.inject_header(changed_h))
    must_reject(lambda: module.inject_cpp(changed_cpp))
    must_reject(lambda: module.inject_header("invalid header"))
    must_reject(lambda: module.inject_cpp("invalid cpp"))


def validate_isolation(module):
    """Creating an overlay may write only inside the temporary tree."""
    original = module.immutable_hashes()
    with TemporaryDirectory(prefix="usp-lcd-overlay-unit-") as folder:
        overlay = module.make_overlay(Path(folder))
        assert (overlay / "refresh_profile.h").is_file()
        assert (overlay / "lvgl_native_copy_policy.h").is_file()
        assert (overlay / module.HEADER).is_file()
        assert (overlay / module.CPP).is_file()
    assert module.immutable_hashes() == original


def main():
    """Exercise identity/compatibility rules without network or compiler."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    module = load()
    validate_injection(module)
    validate_isolation(module)
    logger.info("LCD_HEALTH_OVERLAY_NATIVE=PASS fail_closed isolated")


if __name__ == "__main__":
    main()
