#!/usr/bin/env python3
"""Reject unsafe changes to QR428 fullscreen image-cache color bypass."""

import argparse
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "firmware/include/usp_fullscreen_map_cache_qr428.h"
RENDER = ROOT / "firmware/include/usp_map_cache_renderer_qr428.h"


def check(cache, renderer):
    """Require color equality before cache drop and preserve old dirty path."""
    needle = "if (renderer_.same_colors(colors)) {"
    guard = cache.index(needle)
    after = cache.index("lv_image_cache_drop(&descriptor_);", guard)
    update = cache.index("renderer_.update(colors);", after)
    assert guard < after < update
    fragment = cache[guard:after]
    assert fragment.count("return true;") == 1
    for clause in ("this->show_ready_(false);",
                   "this->log_update_(false, started);",
                   "requested_ms_ = started;",
                   "++request_sequence_;"):
        assert clause in fragment
    assert "ready_ && std::equal(colors, colors + 27, colors_)" in renderer
    assert "if (!renderer_.ready()) {" in cache[:guard]
    assert "this->show_ready_(changed);" in cache[update:]


def mutate_guard(cache, old, new):
    """Change a token only in the isolated QR428 no-change branch."""
    boundary = "if (renderer_.same_colors(colors)) {"
    before, after = cache.split(boundary, 1)
    assert old in after
    return before + boundary + after.replace(old, new, 1)


def mutations(cache, render):
    """Deliberately break isolation, bypass, color comparison and side effects."""
    yield cache.replace("if (renderer_.same_colors(colors)) {",
                        "if (false) {", 1), render
    yield cache.replace("this->show_ready_(false);",
                        "// no present-state preservation", 1), render
    yield cache.replace("this->log_update_(false, started);",
                        "// missing logging", 1), render
    yield mutate_guard(cache, "requested_ms_ = started;",
                        "// timestamp removed"), render
    yield mutate_guard(cache, "++request_sequence_;",
                        "// sequence lost"), render
    yield cache.replace("renderer_.update(colors);",
                        "renderer_.reset();", 1), render
    yield cache, render.replace("colors + 27", "colors + 26", 1)
    yield cache, render.replace("ready_ && std::equal",
                                "std::equal", 1)


def main():
    """Require eight broken source candidates to fail closed."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    cache = CACHE.read_text()
    render = RENDER.read_text()
    check(cache, render)
    failures = 0
    for bad_cache, bad_render in mutations(cache, render):
        try:
            check(bad_cache, bad_render)
        except (AssertionError, ValueError):
            failures += 1
        else:
            raise AssertionError("Unsafe QR428 mutation unexpectedly accepted")
    assert failures == 8
    logger.info("QR428_FULLSCREEN_CACHE_NEGATIVE=PASS cases={} "
                "no_device=true", failures)


if __name__ == "__main__":
    main()
