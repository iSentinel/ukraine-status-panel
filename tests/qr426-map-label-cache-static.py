#!/usr/bin/env python3
"""Validate isolated QR426 Map static localization cache and provenance."""

import argparse
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "firmware/ukraine-status-panel-map-no-freeze-source-0.115.425-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-map-localize-cache-source-0.115.426-dev.yaml"
PROFILE = ROOT / "firmware/ukraine-status-panel-map-localize-cache-0.115.426-dev.yaml"
DIR = ROOT / "artifacts/0.115.426-dev-map-localize-cache-20261114"


def digest(path):
    """Hash one actual source file, never a symlink."""
    assert path.is_file() and not path.is_symlink()
    return sha256(path.read_bytes()).hexdigest()


def section(text):
    """Return exact page-map localization script, not other pages."""
    begin = "  - id: localize_page_map\n"
    end = "  - id: refresh_shelly_power_ui\n"
    assert text.count(begin) == 1 and text.count(end) == 1
    start = text.index(begin)
    return text[start:text.index(end, start)]


def reverse_cache(text):
    """Prove the candidate equals QR425 except the intended cache gate."""
    marker = (
        "  # QR426: do not invalidate static map text on warm same-language entry.\n"
        "  # The sentinel forces first-time setup after every reboot.\n"
        "  - id: map_static_localized_language\n"
        "    type: uint8_t\n"
        "    restore_value: no\n"
        '    initial_value: "255"\n')
    assert text.count(marker) == 1
    text = text.replace("\n" + marker, "", 1)
    src = section(text)
    begin = "  - id: localize_page_map\n    mode: restart\n    then:\n"
    guard = (
        "      - if:\n"
        "          condition:\n"
        "            lambda: |-\n"
        "              return id(map_static_localized_language) != id(ui_language);\n"
        "          then:\n")
    commit = (
        "            - lambda: |-\n"
        "                id(map_static_localized_language) = id(ui_language);\n")
    refresh = "      - script.execute: refresh_selected_region_name_ui\n"
    assert src.startswith(begin + guard)
    assert src.count(commit) == 1 and src.count(refresh) == 1
    first = len(begin + guard)
    end = src.index(commit, first)
    branches = src[first:end].rstrip("\n").split("\n")
    assert all(line.startswith("      ") for line in branches)
    original = "\n".join(line[6:] for line in branches) + "\n"
    restored = begin + original + src[end + len(commit):]
    text = text.replace(src, restored, 1)
    return text


def check_source(text):
    """Check all translations are conditional and all live data stays live."""
    s = section(text)
    assert s.count("id(map_static_localized_language) != id(ui_language)") == 1
    assert s.count("id(map_static_localized_language) = id(ui_language)") == 1
    assert s.count("- lvgl.label.update:") == 24
    assert s.count("- lvgl.button.update:") == 15
    assert s.count("return id(ui_language) ==") == 3
    assert s.index("id(map_static_localized_language) =") < s.index(
        "script.execute: refresh_selected_region_name_ui")
    for dynamic in ("refresh_selected_region_name_ui",
                    "refresh_selected_threat_ui",
                    "refresh_dashboard_map_ui", "refresh_fullscreen_i18n"):
        assert s.count("script.execute: " + dynamic) == 1
    assert reverse_cache(text) == OLD.read_text(encoding="utf-8")


def check_manifest():
    """Pin the prior image, candidate source, profile and exact diff."""
    manifest = json.loads((DIR / "source-only-manifest.json").read_text())
    assert manifest["status"] == "QR426_SOURCE_ONLY_UNDEPLOYED"
    assert manifest["new_ota"] == 0 and manifest["new_uart"] == 0
    assert digest(OLD) == manifest["parent_source_sha256"]
    assert digest(NEW) == manifest["candidate_source_sha256"]
    assert digest(PROFILE) == manifest["profile_sha256"]
    patch = "".join(unified_diff(
        OLD.read_text().splitlines(keepends=True),
        NEW.read_text().splitlines(keepends=True),
        fromfile=str(OLD.relative_to(ROOT)), tofile=str(NEW.relative_to(ROOT))))
    saved = DIR / "qr426-map-static-label-cache.patch"
    assert saved.read_text() == patch
    assert digest(saved) == manifest["patch_sha256"]
    assert '"0.115.426-dev"' in PROFILE.read_text()


def main():
    """Require exact-scoped source change, preserving dynamic data and history."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_manifest()
    check_source(NEW.read_text(encoding="utf-8"))
    logger.info("QR426_MAP_LABEL_CACHE_STATIC=PASS scope=EXACT "
                "static_labels=39 dynamic_updates=4 noOTA=TRUE")


if __name__ == "__main__":
    main()
