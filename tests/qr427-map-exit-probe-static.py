#!/usr/bin/env python3
"""Verify isolated QR427 diagnostic hooks for owner-reported Map exit flicker."""

import argparse
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "firmware/ukraine-status-panel-map-localize-cache-source-0.115.426-dev.yaml"
SOURCE = ROOT / "firmware/ukraine-status-panel-map-exit-probe-source-0.115.427-dev.yaml"
PROFILE = ROOT / "firmware/ukraine-status-panel-map-exit-probe-0.115.427-dev.yaml"
EVIDENCE = ROOT / "artifacts/0.115.427-dev-map-exit-probe-source-only-20261114"
EXPECTED_PARENT = "87023a3e8d9f39ddadd84de7f5737249bdd8678ba2fd620435a92594d4ca5aa6"


def digest(path):
    """Hash a real source artifact rather than following an alias."""
    assert path.is_file() and not path.is_symlink()
    return sha256(path.read_bytes()).hexdigest()


def block(text, start, end):
    """Return one named YAML section, requiring unique boundaries."""
    assert text.count(start) == 1
    first = text.index(start)
    last = text.index(end, first + len(start))
    return text[first:last]


def check_routes(text):
    """Require three Map exits and bounded, non-mutating render probes."""
    nav = block(text, "  - id: navigate_lcd_page\n",
                "  # M2 production fast-first-paint")
    sync = block(text, "  - id: sync_lcd_navigation_page\n",
                 "  - id: refresh_lcd_navigation\n")
    full = block(text, "          - button:\n              id: map_fullscreen_button\n",
                 "          - obj:\n              id: alert_map_touch_surface\n")
    assert "if (page != 0 && page != 2) return;" in nav
    assert "lv_display_get_screen_active(display) != id(page_map).obj" in nav
    assert "id(page_home).obj" in nav
    assert "id(page_weather).obj" in nav
    assert "id(page_weather_full).obj" in nav
    assert "probe.begin(display, target, page, false)" in nav
    assert "probe.begin(display, id(page_map_full).obj, 6, false)" in full
    assert "lv_display_get_screen_active(display) == id(page_map).obj" in full
    assert full.index("QR427_MAP_EXIT_REQ") < full.index("lvgl.page.show:")
    assert nav.index("QR427_MAP_EXIT_REQ") < nav.index("script.execute: show_home_fast")
    assert "from == 1 && (page == 0 || page == 2 || page == 6)" in sync
    assert "QR427_MAP_EXIT_ON_LOAD" in sync
    assert text.count("QR427_MAP_EXIT_REQ") == 2
    assert text.count("QR427_MAP_EXIT_ON_LOAD") == 1
    assert text.count("probe.begin(display,") == 2
    assert text.count("id(qr427_map_exit_probe_finish).execute()") == 2
    return True


def check_lifetime(text):
    """Ensure no refresh cadence or RGB buffer code was touched."""
    snippet = block(text, "  - id: qr427_map_exit_probe_finish\n",
                    "  - id: navigate_lcd_page\n")
    assert "mode: restart" in snippet
    assert "delay: 2000ms" in snippet
    assert "usp_transition::probe().finish();" in snippet
    assert text.count("id(qr427_map_exit_probe_finish).stop()") == 2
    assert text.count("probe.finish();") == 2
    assert "QR425_MAP_ENTRY" in text
    assert "set_page(static_cast<uint8_t>(page));" in text
    assert "HOME_FAST_NAV first_paint=LVGL cache=DISABLED" in text
    assert "animation: NONE" in text
    return True


def check_provenance():
    """Require an exact pinned patch and no changes to parental QR426."""
    manifest = json.loads((EVIDENCE / "source-only-manifest.json").read_text())
    assert manifest["parent_source_sha256"] == EXPECTED_PARENT
    assert digest(PARENT) == EXPECTED_PARENT
    assert digest(SOURCE) == manifest["source_sha256"]
    assert digest(PROFILE) == manifest["profile_sha256"]
    assert manifest["ota_attempts"] == manifest["uart_opens"] == 0
    assert manifest["physical_optical_fix_proven"] is False
    patch = EVIDENCE / "qr427-map-exit-diagnostic.patch"
    assert digest(patch) == manifest["patch_sha256"]
    expected_patch = "".join(unified_diff(
        PARENT.read_text().splitlines(keepends=True),
        SOURCE.read_text().splitlines(keepends=True),
        fromfile=str(PARENT.relative_to(ROOT)),
        tofile=str(SOURCE.relative_to(ROOT))))
    assert patch.read_text() == expected_patch
    assert len(manifest["map_exit_routes"]) == 3
    return manifest


def main():
    """Validate candidate source hooks without physical device commands."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    data = SOURCE.read_text()
    check_provenance()
    check_routes(data)
    check_lifetime(data)
    logger.info("QR427_MAP_EXIT_PROBE_STATIC=PASS routes=3 "
                "LVGL_render_probe=bounded source_only=true noOTA=true")


if __name__ == "__main__":
    main()
