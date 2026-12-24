#!/usr/bin/env python3
"""Check QR428 isolated cache guard, frozen parent, and changed-write order."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
EVIDENCE = ROOT / (
    "artifacts/0.115.428-dev-fullscreen-cache-color-guard-source-only-20261114"
)


def digest(path):
    """Hash a regular file for immutable, version-specific evidence."""
    assert path.is_file() and not path.is_symlink()
    return sha256(path.read_bytes()).hexdigest()


def verify():
    """Ensure both new header bodies retain required cache semantics."""
    details = json.loads((EVIDENCE / "qr428-source-only-manifest.json").read_text())
    old = FIRMWARE / "ukraine-status-panel-map-exit-probe-source-0.115.427-dev.yaml"
    new = FIRMWARE / "ukraine-status-panel-fullscreen-color-guard-source-0.115.428-dev.yaml"
    cache = FIRMWARE / "include/usp_fullscreen_map_cache_qr428.h"
    renderer = FIRMWARE / "include/usp_map_cache_renderer_qr428.h"
    assert digest(old) == details["parent_source_sha256"]
    for key, path in (("source", new), ("cache", cache), ("renderer", renderer)):
        assert digest(path) == details["files_sha256"][key]
    text = cache.read_text()
    comparison = renderer.read_text()
    guard = text.index("if (renderer_.same_colors(colors))")
    drop = text.index("lv_image_cache_drop(&descriptor_);")
    update = text.index("renderer_.update(colors);")
    assert guard < drop < update
    branch = text[guard:drop]
    for token in ("this->show_ready_(false);", "this->log_update_(false, started);",
                  "++request_sequence_;", "requested_ms_ = started;", "return true;"):
        assert token in branch
    assert "ready_ && std::equal(colors, colors + 27, colors_)" in comparison
    assert text.count('usp_map_cache_renderer_qr428.h') == 1
    assert "usp_map_cache_renderer_qr428.h" in new.read_text()
    assert "usp_fullscreen_map_cache_qr428.h" in new.read_text()
    assert details["ota_attempts"] == details["uart_opens"] == 0
    assert details["production_release"] == "NO_GO"
    return details



def verify_exact_delta():
    """Reconstruct frozen QR427 files from the QR428 isolated copies."""
    old_source = (FIRMWARE /
                  "ukraine-status-panel-map-exit-probe-source-0.115.427-dev.yaml")
    new_source = (FIRMWARE /
                  "ukraine-status-panel-fullscreen-color-guard-source-0.115.428-dev.yaml")
    restored = new_source.read_text()
    for before, after in (
        ("include/usp_map_cache_renderer_qr428.h",
         "include/usp_map_cache_renderer.h"),
        ("include/usp_fullscreen_map_cache_qr428.h",
         "include/usp_fullscreen_map_cache.h"),
    ):
        assert restored.count(before) == 1
        restored = restored.replace(before, after, 1)
    assert restored == old_source.read_text()

    new_renderer = (FIRMWARE / "include/usp_map_cache_renderer_qr428.h").read_text()
    old_renderer = (FIRMWARE / "include/usp_map_cache_renderer.h").read_text()
    added = (
        "\n  // QR428: compare the exact current RGB565 palette before cache drops.\n"
        "  bool same_colors(const uint16_t (&colors)[27]) const {\n"
        "    return ready_ && std::equal(colors, colors + 27, colors_);\n"
        "  }\n"
    )
    assert new_renderer.count(added) == 1
    assert new_renderer.replace(added, "", 1) == old_renderer

    new_cache = (FIRMWARE / "include/usp_fullscreen_map_cache_qr428.h").read_text()
    old_cache = (FIRMWARE / "include/usp_fullscreen_map_cache.h").read_text()
    added_guard = (
        "    // QR428: an unchanged palette cannot modify any RGB565 pixels.\n"
        "    if (renderer_.same_colors(colors)) {\n"
        "      requested_ms_ = started;\n"
        "      ++request_sequence_;\n"
        "      this->show_ready_(false);\n"
        "      this->log_update_(false, started);\n"
        "      return true;\n"
        "    }\n"
    )
    assert new_cache.count(added_guard) == 1
    recovered = new_cache.replace(added_guard, "", 1)
    recovered = recovered.replace("usp_map_cache_renderer_qr428.h",
                                  "usp_map_cache_renderer.h", 1)
    assert recovered == old_cache

def main():
    """Verify QR428 remains isolated and cache-drop order remains safe."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    verify_exact_delta()
    result = verify()
    logger.info("QR428_FULLSCREEN_CACHE_STATIC=PASS colors={} "
                "drop_before_write=true physical=UNCHANGED",
                result["guard_full_palette_rgb565_count"])


if __name__ == "__main__":
    main()
