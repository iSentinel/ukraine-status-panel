#!/usr/bin/env python3
"""Verify QR428 LVGL no-op visibility semantics without device access."""

import argparse
from hashlib import sha256
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "firmware/.esphome/.esphome/build/usp-fullscreen-cache-0-115-428"
LVGL = BUILD / "managed_components/lvgl__lvgl/src/core/lv_obj.c"
CACHE = ROOT / "include/usp_fullscreen_map_cache_qr428.h"


def function_body(text, signature, next_signature):
    """Return the section between two C function entry points."""
    assert text.count(signature) == 1
    after = text.split(signature, 1)[1]
    assert next_signature in after
    return after.split(next_signature, 1)[0]


def check():
    """Prove redundant hidden-state operations return before invalidation."""
    assert LVGL.is_file() and CACHE.is_file()
    source = LVGL.read_text()
    add = function_body(source, "void lv_obj_add_flag(", "void lv_obj_remove_flag(")
    remove = function_body(source, "void lv_obj_remove_flag(", "void lv_obj_set_flag(")
    assert "if(lv_obj_has_flag(obj, f))" in add
    assert add.index("if(lv_obj_has_flag(obj, f))") < add.index("lv_obj_invalidate(obj)")
    assert "if(!lv_obj_has_flag_any(obj, f))" in remove
    assert remove.index("if(!lv_obj_has_flag_any(obj, f))") < remove.index("lv_obj_invalidate(obj)")
    cache = CACHE.read_text()
    assert "if (renderer_.same_colors(colors))" in cache
    assert "this->show_ready_(false);" in cache
    assert "if (changed) lv_obj_invalidate(image_);" in cache
    assert "lv_obj_clear_flag(image_, LV_OBJ_FLAG_HIDDEN);" in cache
    assert "lv_obj_add_flag(originals_[index], LV_OBJ_FLAG_HIDDEN);" in cache
    return sha256(LVGL.read_bytes()).hexdigest()


def main():
    """Run read-only assertions against the frozen build's LVGL source."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    source_sha = check()
    logger.info("QR428_LVGL_VISIBILITY_IDEMPOTENCE=PASS lvgl_sha256={} "
                "no_flash_no_optical_proof=true", source_sha)


if __name__ == "__main__":
    main()
