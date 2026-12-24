#!/usr/bin/env python3
"""Verify QR427 shared LVGL timing analysis on saved real evidence."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/qr427-shared-render-phase-audit.py"
BASE = ROOT / (
    "artifacts/0.115.427-dev-map-exit-probe-source-only-20261114/"
    "owner-map-exit-retest-20261114-192627-k5IB"
)


def module():
    """Import actual read-only analyzer, no subprocess or device contact."""
    spec = spec_from_file_location("qr427_shared_render", SOURCE)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_real_saved_log(tool):
    """Require known 94 selected profiles and conservative status."""
    result = tool.analyze(BASE / "native-map-exit.private.log")
    frozen = json.loads(
        (BASE / "shared-render-phase-sampled-20261114.json").read_text()
    )
    assert result == frozen
    assert result["sampled_refresh_records"] == 94
    assert result["sampled_wait_records"] == 2
    assert result["phases"]["handler_ms"]["median"] == 571.5
    assert result["phases"]["render_ms"]["median"] == 497
    assert result["render_share_percent_selected_records"]["median"] == 86.45
    assert result["rgb_hard_restart_markers"] == 0
    assert result["physical_optical_acceptance"] is False
    assert "not all-frame medians" in result["sampling_warning"]


def test_exact_firmware_markers():
    """Require marker formats and rate limiting from actual source."""
    cpp = (ROOT / "components/lvgl/lvgl_esphome.cpp").read_text()
    profile = (ROOT / "components/lvgl/refresh_profile.h").read_text()
    assert "LVGL_REFRESH_PROFILE seq=%u handler_ms=%u" in cpp
    assert "LVGL_FLUSH_WAIT_PROFILE seq=%u wait_ms=%u" in cpp
    assert "sample.handler_ms, 50, 8" in cpp
    assert "wait_elapsed_ms, 25, 6" in cpp
    assert "now - last_ms_ >= 1000" in profile


def main():
    """Check real archived numbers and selective-logging interpretation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    test_exact_firmware_markers()
    test_real_saved_log(module())
    logger.info("QR427_SHARED_RENDER_PHASE_STATIC=PASS actual94_wait2 "
                "selected_only_not_optical")


if __name__ == "__main__":
    main()
