#!/usr/bin/env python3
"""Verify AI page dormant, seven-button layout and swipe bypass."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger
import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "firmware/ukraine-status-panel-ai-quota-nav-preview-0.115.470-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-ai-hidden-preview-0.115.471-dev.yaml"
VISIBLE = (
    ("lcd_nav_home", 0, 0), ("lcd_nav_map", 144, 1),
    ("lcd_nav_weather", 288, 2), ("lcd_nav_power", 432, 3),
    ("lcd_nav_spotify", 576, 12), ("lcd_nav_clock", 720, 9),
    ("lcd_nav_settings", 864, 5),
)


def find(tree, ident):
    """Find an LVGL object by ID, without matching action references."""
    items = []
    def visit(node):
        if isinstance(node, dict):
            if node.get("id") == ident and ("x" in node or "widgets" in node):
                items.append(node)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)
    visit(tree)
    assert len(items) == 1, (ident, len(items))
    return items[0]


def verify_source(old, new):
    """Retain the dormant page, data schema and all unrelated widgets."""
    old_pages = {p["id"]: p for p in old["lvgl"][0]["pages"]}
    new_pages = {p["id"]: p for p in new["lvgl"][0]["pages"]}
    assert old_pages.keys() == new_pages.keys()
    assert old_pages["page_ai_quota466"] == new_pages["page_ai_quota466"]
    assert old_pages["page_history"] == new_pages["page_history"]
    assert old_pages["page_settings"] == new_pages["page_settings"]
    assert all(old_pages[k] == new_pages[k] for k in old_pages)
    for section in ("api", "ota", "wifi", "sensor", "globals", "psram", "esp32"):
        assert old[section] == new[section], section
    assert "ai_quota_window" in NEW.read_text()
    for ident in ("lcd_nav_ai470", "lcd_navigation_menu_ai466"):
        before, after = find(old, ident), find(new, ident)
        assert before.get("on_click") and not after.get("on_click"), ident
        assert after["hidden"] == "true" and after["clickable"] == "false"
    assert find(new, "settings_history470_button") == find(old, "settings_history470_button")
    nav = [find(new, ident) for ident, _, _ in VISIBLE]
    assert [int(item["x"]) for item in nav] == [x for _, x, _ in VISIBLE]
    assert all(int(item["width"]) == 136 for item in nav)
    assert nav[-1]["x"] == "864" and 864 + 136 == 1000
    assert all(int(item["on_click"][0]["script.execute"]["page"]) == page
               for item, (_, _, page) in zip(nav, VISIBLE))
    return len(nav)


def verify_navigation():
    """Compile the actual firmware swipe expression against the shared helper."""
    source = NEW.read_text()
    body = source[source.index("          const uint8_t logical = page;"):
                  source.index('          ESP_LOGI("usp.navigation", "LCD_SWIPE')]
    code = '#include "usp_swipe_navigation.h"\n#include <cassert>\n'
    code += 'using namespace usp_lcd_gesture;\n'
    code += "uint8_t mapped(uint8_t page, Action action) {\n"
    code += body + "return next;\n}\n"
    code += """int main() {
 const uint8_t ring[]={0,1,2,3,12,9};
 for(unsigned i=0;i<6;++i) {
  assert(mapped(ring[i],Action::NEXT)==ring[(i+1)%6]);
  assert(mapped(ring[i],Action::PREVIOUS)==ring[(i+5)%6]);
  assert(mapped(ring[i],Action::NONE)==ring[i]);
 }
 for (auto p:{4,5,10,13}) {
  assert(mapped(p,Action::NEXT)==0);
  assert(mapped(p,Action::PREVIOUS)==9);
  assert(mapped(p,Action::NONE)==p);
 }
}"""
    with TemporaryDirectory() as temp:
        path = Path(temp) / "swipe.cpp"
        path.write_text(code)
        command = ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                   "-I", str(ROOT/"include"), str(path),
                   "-o", str(path.with_suffix(""))]
        subprocess.run(command, check=True, timeout=25)
        subprocess.run([str(path.with_suffix(""))], check=True, timeout=5)
    assert "lambda: return false && page == 13;" in source
    assert source.count("page: 13") == 1, "Only page on_load may keep ID 13"
    assert "      - script.execute: refresh_ai_quota466\n      # WEB_RUNTIME_BEGIN: spotify-local-tick" not in source
    assert re.search(r"const unsigned pages\[\] = \{0, 1, 2, 3, 12, 9, 5\};", source)
    return 30


def main():
    """Write source-only acceptance evidence, never claim hardware success."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    old, new = (yaml.load(p.read_text(), Loader=yaml.BaseLoader)
                for p in (OLD, NEW))
    n = verify_source(old, new)
    swipe = verify_navigation()
    report = {
        "status": "PASS", "nav_buttons": n, "swipe_cases": swipe,
        "ai_page_compiled_in": True, "ai_page_ui_entry_points": 0,
        "history_in_settings": True, "api_preserved": True,
        "new_ota": False, "physical_acceptance": False,
    }
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    logger.info("HIDDEN_AI471=PASS buttons={} swipes={}", n, swipe)


if __name__ == "__main__":
    main()
