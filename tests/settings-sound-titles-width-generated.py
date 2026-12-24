#!/usr/bin/env python3
"""Measure localized sound titles against actual generated Noto Sans."""

import argparse
import importlib.util
from pathlib import Path
import re

from loguru import logger

ROOT = Path.cwd() if Path("firmware").is_dir() else Path(__file__).resolve().parents[1]
DEFAULT_CPP = ROOT / (
    "firmware/.esphome/.esphome/build/"
    "usp-r43313-sound-titles-0-115-440/src/main.cpp"
)


def measure(main: Path, header: Path) -> None:
    """Compare six headings against 7-inch screen widget widths."""
    spec = importlib.util.spec_from_file_location(
        "usp_generated_font", ROOT / "tests/settings-touch-width-generated.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    source = main.read_text()
    assert "usp_settings_sound_titles::interface_title(lang)" in source
    values = re.findall(r'"(?:[^"\\]|\\.)*"', header.read_text())
    assert len(values) == 6
    fonts = (reader.glyphs(source, "usp_i18n_22"),
             reader.glyphs(source, "usp_i18n_18"))
    widths = []
    for index, token in enumerate(values):
        group = 0 if index < 3 else 1
        width = reader.text_width(token[1:-1], fonts[group])
        assert width > 0 and width <= (674 if group == 0 else 220)
        widths.append(width)
    logger.info("R43313_SOUND_TITLE_WIDTH=PASS generated_glyphs={} "
                "interface_max={} alarm_max={}", len(widths),
                max(widths[:3]), max(widths[3:]))


def main() -> None:
    """Check a compiled source without contacting the physical panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-cpp", type=Path, default=DEFAULT_CPP)
    parser.add_argument("--header", type=Path,
                        default=ROOT / "include/usp_settings_sound_titles.h")
    args = parser.parse_args()
    measure(args.main_cpp, args.header)


if __name__ == "__main__":
    main()
