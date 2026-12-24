#!/usr/bin/env python3
"""Measure all seven localized navigation labels using generated .471 glyphs."""

import argparse
import json
from pathlib import Path
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
FONT = runpy.run_path(str(ROOT / "tests/settings-touch-width-generated.py"))
LABELS = (
    ("Огляд", "Карта", "Погода", "Живлення", "Spotify", "Годинник", "Налашт."),
    ("Обзор", "Карта", "Погода", "Питание", "Spotify", "Часы", "Настройки"),
    ("Overview", "Map", "Weather", "Power", "Spotify", "Clock", "Settings"),
)


def main():
    """Check actual generated font, source-localized text, and seven slots."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main = args.main.read_text()
    glyphs = FONT["glyphs"](main, "usp_i18n_18")
    rows = []
    for language, texts in enumerate(LABELS):
        for index, label in enumerate(texts):
            width = FONT["text_width"](label, glyphs)
            assert width <= 136 - 12, (language, index, label, width)
            rows.append({"locale": ("uk", "ru", "en")[language],
                         "index": index, "label": label, "text_width": width,
                         "button_width": 136})
    record = {"status": "PASS", "checks": len(rows), "source": str(args.main),
              "physical_acceptance": False, "samples": rows}
    with args.output.open("x") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    logger.info("HIDDEN_AI_GLYPHS=PASS checks={}", len(rows))


if __name__ == "__main__":
    main()
