#!/usr/bin/env python3
"""Check local Settings feedback and its shared LCD/Web setters."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    ("set_alert_palette", "settings_palette_feedback", "palette_standard_button",
     "web_alert_palette_select", 297, 330),
    ("set_ui_language", "settings_language_feedback", "lang_ua_button",
     "web_ui_language_select", 163, 192),
    ("set_sound_enabled", "settings_sound_feedback", "settings_sound_toggle_button",
     "web_panel_sounds_enabled", 152, 200),
)


def block(text, identifier, kind=None):
    """Find the definition, excluding references in update actions."""
    if kind:
        pattern = rf"(?m)^ +- {kind}\n( +)id: {identifier}$"
        start = re.search(pattern, text)
    else:
        start = re.search(rf"(?m)^( +)- id: {identifier}$", text)
    assert start, identifier
    rest = text[start.end():]
    depth = len(start.group(1))
    boundary = depth - 1 if kind else depth
    end = re.search(rf"(?m)^ {{0,{boundary}}}\S", rest)
    assert end, identifier
    return rest[:end.start()]


def check_layout(text):
    """Check placement and shared routing from both controls."""
    for script, label, lcd, web, y, following in FIELDS:
        widget = block(text, label, "label:")
        assert f"y: {y}\n" in widget, label
        assert y + 27 <= following, label
        assert 'height: 27\n' in widget and 'text: ""\n' in widget, label
        setter = block(text, script)
        assert f"id({label})" in block(text, "render_settings_change_feedback"), label
        assert "render_settings_change_feedback" in setter, script
        assert "Result::Applied" in setter and "Result::Unchanged" in setter
        assert f"id: {script}" in block(text, lcd, "button:"), lcd
        assert f"id: {script}" in block(text, web, "platform: template"), web
    for field in ("set_alert_palette", "set_ui_language"):
        assert "Result::Rejected" in block(text, field), field
    assert "clear_settings_change_feedback" in block(text, "page_settings")
    assert "clear_settings_change_feedback" in block(text, "select_settings_section")
    renderer = block(text, "render_settings_change_feedback")
    assert "page_settings" in renderer and "lcd_navigation_ready" in renderer


def check_text():
    """Compile the actual translations and check outcomes in each language."""
    source = r'''
#include "usp_settings_change_feedback.h"
#include <cassert>
#include <cstring>
using namespace usp_settings_change_feedback;
int main() {
  for (unsigned lang = 0; lang < 3; ++lang) {
    assert(message(lang, 0).text[0] == '\0');
    assert(message(lang, 1).color != message(lang, 3).color);
    for (int state = 1; state <= 3; ++state) {
      assert(message(lang, state).text[0] != '\0');
      for (int next = state + 1; next <= 3; ++next)
        assert(std::strcmp(message(lang, state).text, message(lang, next).text));
    }
  }
  assert(std::strcmp(message(2, 1).text, "Applied") == 0);
  assert(message(2, -1).text[0] == '\0');
  assert(message(2, 4).text[0] == '\0');
}
'''
    with tempfile.TemporaryDirectory(prefix="usp-settings-feedback-") as temp:
        binary = Path(temp) / "test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(ROOT / "include"), "-x", "c++", "-", "-o", str(binary)],
            input=source, text=True, check=True, timeout=30,
        )
        subprocess.run([str(binary)], check=True, timeout=10)


def main():
    """Check the selected source without reading secrets or contacting hardware."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=os.environ.get(
        "USP_CONFIG", str(ROOT / "firmware" /
                          "ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml")
    ))
    config = parser.parse_args().config
    check_layout(config.read_text())
    check_text()
    logger.info("SETTINGS_CHANGE_FEEDBACK=PASS fields=3 languages=3 shared_setters=3")


if __name__ == "__main__":
    main()
