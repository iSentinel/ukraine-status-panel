#!/usr/bin/env python3
"""Validate QR427 page-load inventory against immutable source and routes."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/qr427-page-load-work-audit.py"
OUT = ROOT / (
    "artifacts/0.115.427-dev-map-exit-probe-source-only-20261114/"
    "page-load-work-inventory-20261114.json"
)


def analyzer():
    """Load pure source inspection without device or network access."""
    spec = spec_from_file_location("qr427_page_work", SCRIPT)
    result = module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def verify():
    """Match saved report to source and assert actual route contracts."""
    code = analyzer()
    saved = json.loads(OUT.read_text())
    live = code.assess(ROOT / code.SOURCE)
    assert saved["source_sha256"] == live["source_sha256"]
    assert saved["pages"] == live["pages"]
    assert saved["detected_page_count"] == 5
    assert saved["optical_fix_verified"] is False
    assert saved["production_release"] == "NO_GO"
    calls = {key: value["on_load_scripts"]
             for key, value in saved["pages"].items()}
    assert len(calls["page_home"]) == 5
    assert "refresh_dashboard_map_ui" in calls["page_home"]
    assert "refresh_dashboard_ui" in calls["page_home"]
    assert "refresh_alert_map_palette_ui" in calls["page_map"]
    assert "schedule_fullscreen_threat_icons_refresh" in calls["page_map_full"]
    assert "refresh_dashboard_weather_ui" in calls["page_weather"]
    assert "sync_lcd_navigation_page" in calls["page_weather_full"]
    assert saved["source_sha256"] == sha256((ROOT / code.SOURCE).read_bytes()).hexdigest()


def main():
    """Ensure source-side page audit is reproducible and no optical PASS."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify()
    logger.info("QR427_PAGE_LOAD_WORK_STATIC=PASS pages5 "
                "home5_weather3_map3_fullmap3 no_ota")


if __name__ == "__main__":
    main()
