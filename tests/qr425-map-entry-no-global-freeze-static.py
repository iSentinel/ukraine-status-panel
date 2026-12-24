#!/usr/bin/env python3
"""Verify isolated QR425 map entry without a frozen global LVGL timer."""

import argparse
import difflib
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "firmware/ukraine-status-panel-map-guard-source-0.115.424-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-map-no-freeze-source-0.115.425-dev.yaml"
PROFILE = ROOT / "firmware/ukraine-status-panel-map-no-freeze-0.115.425-dev.yaml"
ARTIFACTS = ROOT / "artifacts/0.115.425-dev-map-entry-source-only-20261114"
MANIFEST = ARTIFACTS / "qr425-source-only-manifest.json"
PATCH = ARTIFACTS / "qr425-map-entry-no-global-freeze.patch"


def sha(path):
    """Hash an actual regular file, rejecting symlink provenance."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or linked QR425 evidence: {path}")
    return sha256(path.read_bytes()).hexdigest()


def section(text, name, next_name):
    """Extract one ESPHome script for structural checks."""
    start = f"  - id: {name}\n"
    end = f"  - id: {next_name}\n"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"Script boundary missing: {name}")
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def check_cadence(source):
    """Require that no QR425 code globally throttles LVGL refresh."""
    if ("alert_render_refresh_gate_active" in source
            or "lv_timer_set_period(refresh_timer, 2000UL)" in source):
        raise ValueError("Global freeze still reachable")
    nav = section(source, "sync_lcd_navigation_page",
                  "refresh_lcd_navigation")
    if (nav.count("QR425_MAP_ENTRY ms=%lu") != 1
            or "if (page == 1)" not in nav
            or "lv_timer_set_period(refresh_timer" in nav):
        raise ValueError("Map entry marker or navigation guard invalid")
    return nav


def check_worker(source):
    """Require all original five region batches without yield or freezing."""
    worker = section(source, "alert_render_worker",
                     "qa_render_air_alert_low")
    if (worker.count("usp_alert_region_batch::render(") != 5
            or worker.count("            - delay: 1ms") != 0
            or "lv_timer_set_period(" in worker
            or "mode: queued" not in worker
            or "max_runs: 2" not in worker):
        raise ValueError("Renderer is no longer bounded and synchronous")
    for offset in ("0U, 5U", "5U, 5U", "10U, 5U",
                   "15U, 5U", "20U, 5U"):
        if worker.count("usp_alert_region_batch::render(\n                    " + offset) != 1:
            raise ValueError(f"Missing region batch: {offset}")
    return worker


def check_palette(source):
    """Require conditional palette recolor with no 20ms yielding."""
    palette = section(source, "refresh_alert_map_palette_ui",
                      "alert_render_worker")
    if (palette.count("count: 13") != 1
            or "                        - delay: 20ms" in palette
            or palette.count("QR425_PALETTE_BEGIN ms=%lu") != 1
            or palette.count("QR425_PALETTE_END ms=%lu") != 1
            or palette.count("lv_obj_set_style_image_recolor(") != 1
            or palette.count("id(alert_map_applied_palette) =") != 1):
        raise ValueError("Palette still yields or loses final commit")
    if "id(alert_map_applied_palette) !=" not in palette:
        raise ValueError("Unnecessary repeated palette refresh")
    return palette


def check_original_provenance():
    """Verify locked QR423 and QR424 and isolated QR425 manifest hashes."""
    record = json.loads(MANIFEST.read_text())
    if (sha(OLD) != record["sealed_qr424_source_sha256"]
            or sha(NEW) != record["qr425_source_sha256"]
            or sha(PROFILE) != record["qr425_profile_sha256"]
            or sha(PATCH) != record["qr425_patch_sha256"]
            or record["source_only"] is not True
            or record["owner_firmware_apply_approval"] is not False):
        raise ValueError("Untrusted QR425 candidate manifest")
    legacy = ROOT / "firmware/ukraine-status-panel.yaml"
    if sha(legacy) != record["historical_qr423_sha256"]:
        raise ValueError("QR423 sealed source mutated")
    return record


def check_patch(original, modified):
    """Require exact deterministic diff, not a historical-source rewrite."""
    output = "".join(difflib.unified_diff(
        original.splitlines(keepends=True),
        modified.splitlines(keepends=True),
        fromfile="a/firmware/ukraine-status-panel-map-guard-source-0.115.424-dev.yaml",
        tofile="b/firmware/ukraine-status-panel-map-no-freeze-source-0.115.425-dev.yaml",
        n=5))
    if output.encode() != PATCH.read_bytes():
        raise ValueError("Candidate differs from saved exact patch")


def check_source(source):
    """Assert compositional no-freeze, no-yield and preserved map behavior."""
    check_cadence(source)
    check_worker(source)
    check_palette(source)
    if "id: page_map\n" not in source:
        raise ValueError("Map screen missing")
    if "script.execute: localize_page_map" not in source:
        raise ValueError("Map localization missing")
    if "script.execute: refresh_alert_map_palette_ui" not in source:
        raise ValueError("Map palette trigger missing")
    return True


def main():
    """Run source-only QA with no ESP32 contact or release promotion."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_original_provenance()
    source = NEW.read_text(encoding="utf-8")
    check_source(source)
    check_patch(OLD.read_text(encoding="utf-8"), source)
    logger.info("QR425_MAP_ENTRY_NO_GLOBAL_FREEZE=PASS profile={} "
                "5_batches=SYNC palette=NO_DELAY source_only=1",
                PROFILE.name)


if __name__ == "__main__":
    main()
