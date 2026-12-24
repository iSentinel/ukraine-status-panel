#!/usr/bin/env python3
"""Test the screen texts of nearby threats and fuel prices.

Builds tests/fuel-nearby-text-native.cpp with include/usp_nearby_text.h
and include/usp_fuel_text.h, runs it, and checks that every letter of
these texts exists in the panel fonts usp_i18n_18, _20 and _22 of the
.482 profile (a missing letter would be drawn as an empty space).

Usage:
    python3 tests/fuel-nearby-text-native.py
"""

import argparse
import re

from loguru import logger

from native_cpp_test import ROOT, run_native_test

PROFILE = (ROOT / "firmware/"
           "ukraine-status-panel-design-polish-preview-0.115.482-dev.yaml")
HEADERS = ("include/usp_nearby_text.h", "include/usp_fuel_text.h")
FONTS = ("usp_i18n_18", "usp_i18n_20", "usp_i18n_22")


def font_glyphs(profile_text, font_id):
    """Return every glyph listed for one font id in the profile."""
    block = profile_text.split(f"id: {font_id}\n", 1)[1]
    block = block.split("  - file:", 1)[0]
    glyphs = set()
    for line in re.findall(r'^\s+- "(.*)"$', block, re.MULTILINE):
        glyphs.update(line.encode().decode("unicode_escape").encode(
            "latin-1").decode("utf-8"))
    return glyphs


def text_characters():
    """Return every character used in string literals of the headers."""
    characters = set()
    for header in HEADERS:
        source = (ROOT / header).read_text(encoding="utf-8")
        for literal in re.findall(r'"((?:[^"\\\n]|\\.)*)"', source):
            if literal.endswith(".h"):
                continue  # File names in #include lines.
            characters.update(re.sub(r"%[-0-9.]*[a-z]+|\\n", "", literal))
    return characters


def check_glyphs():
    """Fail when a text uses a letter that a panel font does not have."""
    profile_text = PROFILE.read_text(encoding="utf-8")
    needed = text_characters()
    for font_id in FONTS:
        missing = sorted(needed - font_glyphs(profile_text, font_id))
        if missing:
            raise RuntimeError(f"{font_id} lacks glyphs: {''.join(missing)}")
    logger.info("FONT_GLYPHS=PASS {} characters in {}", len(needed), FONTS)


def main():
    """Run the text test and the font check."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    run_native_test(
        "fuel-nearby-text",
        [ROOT / "tests/fuel-nearby-text-native.cpp"],
        [ROOT / "include", ROOT / "components/usp_neptun",
         ROOT / "components/usp_fuel"])
    check_glyphs()


if __name__ == "__main__":
    main()
