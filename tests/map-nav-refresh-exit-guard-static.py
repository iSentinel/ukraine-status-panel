#!/usr/bin/env python3
"""Verify isolated map-exit guard patch without mutating sealed QR423 inputs."""

import argparse
import difflib
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "firmware/ukraine-status-panel.yaml"
DIR = ROOT / "artifacts/0.115.423-dev-qr-preview-20261113-0312"
PATCH = DIR / "nov13-map-jitter-1855/qr424-map-transition-exit-guard-candidate.patch"
META = DIR / "nov13-map-jitter-1855/qr424-map-transition-exit-guard-metadata.json"
MANIFEST = DIR / "QA-UNSIGNED-MANIFEST.json"


def script_block(text, name, following):
    """Isolate a named ESPHome script within one source string."""
    begin = f"  - id: {name}\n"
    ending = f"  - id: {following}\n"
    assert text.count(begin) == 1
    start = text.index(begin)
    return text[start:text.index(ending, start)]


def make_candidate(base, patch):
    """Rebuild a proposed guard only in memory and verify the exact diff."""
    added = [line[1:] for line in patch.splitlines(keepends=True)
             if line.startswith("+") and not line.startswith("+++")]
    removed = [line for line in patch.splitlines(keepends=True)
               if line.startswith("-") and not line.startswith("---")]
    assert added and not removed
    guard = "".join(added)
    anchor = (
        "          id(lcd_navigation_page) = static_cast<uint8_t>(page);\n"
        "          usp_lcd_navigation::controller().set_page(static_cast<uint8_t>(page));")
    section = script_block(base, "sync_lcd_navigation_page",
                           "refresh_lcd_navigation")
    assert section.count(anchor) == 1
    assert "MAP_NAV_REFRESH_GATE_RELEASE" not in base
    candidate = base.replace(anchor, guard + anchor)
    expected = "".join(difflib.unified_diff(
        base.splitlines(keepends=True),
        candidate.splitlines(keepends=True),
        fromfile="a/firmware/ukraine-status-panel.yaml",
        tofile="b/firmware/ukraine-status-panel.yaml", n=5))
    assert expected == patch
    return candidate


def check_guard(candidate):
    """Require safe release before changing page, only when leaving Map."""
    section = script_block(candidate, "sync_lcd_navigation_page",
                           "refresh_lcd_navigation")
    marker = "if (page != 1 && id(alert_render_refresh_gate_active))"
    assert section.count(marker) == 1
    assert section.count("lv_timer_set_period(refresh_timer, 16UL);") == 1
    assert section.count("lv_timer_ready(refresh_timer);") == 1
    assert section.count("id(alert_render_refresh_gate_active) = false;") == 1
    assert section.index(marker) < section.index(
        "id(lcd_navigation_page) = static_cast<uint8_t>(page);")
    assert "MAP_NAV_REFRESH_GATE_RELEASE" in section


def check_pages(source):
    """Require every ordinary and fullscreen Map navigation callback."""
    for name, number in (("page_home", 0), ("page_map", 1),
                         ("page_map_full", 6)):
        marker = f"      - id: {name}\n"
        assert source.count(marker) == 1
        section = source.split(marker, 1)[1].split("        widgets:", 1)[0]
        assert "id: sync_lcd_navigation_page" in section
        assert f"page: {number}" in section
    worker = script_block(source, "alert_render_worker",
                          "qa_render_air_alert_low")
    assert "lv_timer_set_period(refresh_timer, 2000UL);" in worker
    assert "lv_timer_set_period(refresh_timer, 16UL);" in worker


def main():
    """Verify source provenance and a distinct non-deployed proposal."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    base = BASE.read_text(encoding="utf-8")
    patch = PATCH.read_text(encoding="utf-8")
    metadata = json.loads(META.read_text())
    manifest = json.loads(MANIFEST.read_text())
    assert sha256(base.encode()).hexdigest() == metadata["base_sha256"]
    assert metadata["base_sha256"] == manifest["source_yaml_sha256"]
    assert sha256(patch.encode()).hexdigest() == metadata["patch_sha256"]
    assert metadata["physical_firmware_changed"] is False
    assert metadata["release_approved"] is False
    candidate = make_candidate(base, patch)
    assert sha256(candidate.encode()).hexdigest() == metadata["candidate_sha256"]
    check_guard(candidate)
    check_pages(candidate)
    logger.info("QR424_MAP_EXIT_GUARD_PATCH=PASS candidate_not_deployed "
                "historic_423_source_sha=MATCH")


if __name__ == "__main__":
    main()
