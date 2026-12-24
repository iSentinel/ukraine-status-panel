#!/usr/bin/env python3
"""Check source navigation swap, preserved data, and exact gesture mapping."""

import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger
import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "firmware/ukraine-status-panel-ai-quota-rv11-preview-0.115.469-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-ai-quota-nav-preview-0.115.470-dev.yaml"


def find(tree, ident):
    """Locate a unique object definition, not an action reference."""
    found = []
    def walk(node):
        if isinstance(node, dict):
            if node.get("id") == ident and ("widgets" in node or "x" in node):
                found.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(tree)
    assert len(found) == 1, ident
    return found[0]


def layout(old, new):
    """Verify identical slots, destinations and preserved History widgets."""
    for before, after, page in [
        ("lcd_nav_history", "lcd_nav_ai470", "13"),
        ("settings_ai466_button", "settings_history470_button", "4")]:
        a, b = find(old, before), find(new, after)
        assert all(a[k] == b[k] for k in ("x", "y", "width", "height", "text_font"))
        assert b["on_click"][0]["script.execute"]["page"] == page
    pages = lambda data: {p["id"]: p for p in data["lvgl"][0]["pages"]}
    a, b = pages(old), pages(new)
    assert a.keys() == b.keys()
    assert all(a[k] == b[k] for k in a if k not in ("page_settings", "page_history"))
    before, after = a["page_history"]["widgets"], b["page_history"]["widgets"]
    assert len(after) == len(before) + 1 and before[1:] == after[2:]
    assert after[1]["button"]["id"] == "history_back470"
    assert after[1]["button"]["on_click"][0]["script.execute"]["page"] == "5"
    assert all(old[k] == new[k] for k in ("api", "sensor", "globals", "ota", "wifi"))


def gestures():
    """Compile the actual candidate mapping against the unchanged gesture helper."""
    s = NEW.read_text()
    body = s[s.index("          const uint8_t logical = page;"):s.index('          ESP_LOGI("usp.navigation", "LCD_SWIPE')]
    program = '#include "usp_swipe_navigation.h"\n#include <cassert>\nusing namespace usp_lcd_gesture;\n'
    program += "uint8_t mapped(uint8_t page, Action action) {\n"+body+"return next;\n}\n"
    program += """int main() {
 const uint8_t ring[]={0,1,2,3,13,12,9};
 for(unsigned i=0;i<7;++i) {
  assert(mapped(ring[i],Action::NEXT)==ring[(i+1)%7]);
  assert(mapped(ring[i],Action::PREVIOUS)==ring[(i+6)%7]);
  assert(mapped(ring[i],Action::NONE)==ring[i]);
 }
 for (auto p:{4,5,10}) {
  assert(mapped(p,Action::NEXT)==0);
  assert(mapped(p,Action::PREVIOUS)==9);
  assert(mapped(p,Action::NONE)==p);
 }
}"""
    with TemporaryDirectory() as tmp:
        p = Path(tmp)/"test.cpp"
        p.write_text(program)
        subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-Werror",
                        "-I",str(ROOT/"include"),str(p),"-o",str(p.with_suffix(""))],
                       check=True,timeout=30)
        subprocess.run([str(p.with_suffix(""))],check=True,timeout=5)


def main():
    """Validate routing and text widths against the actual generated fonts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    old, new = [yaml.load(p.read_text(),Loader=yaml.BaseLoader) for p in (OLD,NEW)]
    layout(old,new)
    gestures()
    font = runpy.run_path(str(ROOT/"tests/settings-touch-width-generated.py"))
    main_cpp = (ROOT/"firmware/.esphome/.esphome/build/usp-ai-quota-nav-preview-0-115-470/src/main.cpp").read_text()
    widths = []
    for ident, texts in [
        ("lcd_nav_ai470", ("AI ліміти","AI лимиты","AI Limits")),
        ("settings_history470_button", ("Історія","История","History")),
        ("lcd_navigation_menu_ai466", ("AI ліміти","AI лимиты","AI Limits")),
        ("history_back470", ("Назад","Back"))]:
        widget = find(new,ident)
        table = font["glyphs"](main_cpp,widget["text_font"])
        for text in texts:
            w = font["text_width"](text,table)
            limit = int(widget["width"])-16
            assert w<=limit,(ident,text,w,limit)
            widths.append({"id":ident,"text":text,"width":w,"limit":limit})
    with args.output.open("x") as f:
        json.dump({"status":"PASS","gesture_cases":30,"glyph_widths":widths,
                   "other_pages_unchanged":True,"history_widgets_preserved":True,
                   "api_and_data_config_unchanged":True,"physical_acceptance":False},f,indent=2)
        f.write("\n")
    logger.info("NAV470=PASS gestures=30 widths={}",len(widths))


if __name__ == "__main__":
    main()
