#!/usr/bin/env python3
"""Check .466 actual page geometry and font advances, without physical LCD."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger
import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "firmware/ukraine-status-panel-ai-quota-preview-0.115.466-dev.yaml"
CPP = ROOT / "firmware/.esphome/.esphome/build/usp-ai-quota-preview-0-115-466/src/main.cpp"
FONT = runpy.run_path(str(ROOT / "tests/settings-touch-width-generated.py"))


def widgets(items):
    """Produce explicit widget records with the page's fixed layout."""
    for item in items:
        kind, values = next(iter(item.items()))
        yield kind, values


def bounds(item, width, height):
    """Check a fixed rectangle against its parent's visible area."""
    x, y, w, h = (int(item[k]) for k in ("x", "y", "width", "height"))
    assert x >= 0 and y >= 0 and w > 0 and h > 0
    assert x + w <= width and y + h <= height, item.get("id", "label")


def page_geometry(config):
    """Verify the eight windows and two navigation modes' safe rectangles."""
    data = yaml.load(config, Loader=yaml.BaseLoader)
    pages = data["lvgl"][0]["pages"]
    page = next(p for p in pages if p["id"] == "page_ai_quota466")
    cards, labels = [], {}
    for kind, item in widgets(page["widgets"]):
        bounds(item, 1024, 534)
        if kind == "obj":
            cards.append(item)
            for child_kind, child in widgets(item["widgets"]):
                bounds(child, int(item["width"]), int(item["height"]))
                if child_kind == "label" and "id" in child:
                    labels[child["id"]] = child
        elif kind == "button":
            assert int(item["height"]) >= 48 and int(item["width"]) >= 48
        else:
            labels[item["id"]] = item
    assert len(cards) == 4 and len(labels) == 18
    for i, left in enumerate(cards):
        for right in cards[i+1:]:
            x, y, w, h = (int(left[k]) for k in ("x", "y", "width", "height"))
            a, b, c, d = (int(right[k]) for k in ("x", "y", "width", "height"))
            assert x+w <= a or a+c <= x or y+h <= b or b+d <= y
    return labels, cards


def generated_samples():
    """Run actual C++ view formatter over boundary states in all languages."""
    program = r'''
#include "usp_ai_quota466.h"
#include <iostream>
using namespace usp_ai_quota466;
int main() {
  for (unsigned lang=0;lang<3;++lang) {
    for (auto w : {Window{},Window{100,1800000000,1800000000+527040*60,527040},
                       Window{0,1800000000,0,300},Window{10,1800000000,1800003600,300}})
      for (int64_t now : {0LL,1799999969LL,1800000000LL,1800000900LL,
                          1800000901LL,1800003600LL,2147483647LL}) {
        auto v = view(w,now,lang);
        std::cout << v.value << '\t' << v.status << '\n';
      }
  }
}
'''
    with TemporaryDirectory(prefix="usp-ai466-layout-") as tmp:
        src, binary = Path(tmp)/"case.cpp", Path(tmp)/"case"
        src.write_text(program)
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT/"firmware/ai466"), str(src), "-o",
                        str(binary)], check=True, timeout=30)
        result = subprocess.run([str(binary)], capture_output=True, text=True,
                                check=True, timeout=10)
    return [line.split("\t") for line in result.stdout.splitlines()]


def measure(main, pairs, cards):
    """Use the generated Noto glyph tables, not approximated font metrics."""
    fonts = {n: FONT["glyphs"](main, n) for n in
             ("usp_i18n_18", "usp_i18n_20", "usp_i18n_22", "usp_i18n_28")}
    cases = []
    for value, status in pairs:
        cases += [(value, "usp_i18n_22", 444), (status, "usp_i18n_18", 444)]
    for card in cards:
        title = card["widgets"][0]["label"]
        cases.append((title["text"], title["text_font"], int(title["width"])))
    for value in ("Дані від колектора · Native API",
                  "Данные от коллектора · Native API",
                  "Collector data · Native API"):
        cases.append((value, "usp_i18n_18", 784))
    cases += [(s, "usp_i18n_20", 156) for s in ("Назад", "Back", "AI Usage")]
    cases.append(("AI Usage", "usp_i18n_28", 736))
    result = []
    for value, font, limit in cases:
        width = FONT["text_width"](value, fonts[font])
        assert width <= limit, (value, width, limit)
        result.append({"font": font, "width": width, "limit": limit, "text": value})
    return result


def main():
    """Save measured host evidence; this is not physical touch acceptance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data, main = CFG.read_text(), CPP.read_text()
    labels, cards = page_geometry(data)
    rows = measure(main, generated_samples(), cards)
    report = {"scope": "host source bounds and generated glyph advances",
              "status": "PASS", "resolution": [1024, 600],
              "safe_content_height": 534, "cards": len(cards),
              "labels": len(labels), "measurements": len(rows), "rows": rows,
              "source_sha256": hashlib.sha256(data.encode()).hexdigest(),
              "main_sha256": hashlib.sha256(main.encode()).hexdigest(),
              "physical_acceptance": False}
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    logger.info("AI466_LAYOUT=PASS cards={} measurements={}", len(cards), len(rows))


if __name__ == "__main__":
    main()
