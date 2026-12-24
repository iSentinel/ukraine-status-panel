#!/usr/bin/env python3
"""Check visible-only outage updates and both ends of the Home timeline."""

import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / (
    "firmware/ukraine-status-panel-visible-outage-preview-0.115.463-dev.yaml"
)
MODEL = r"""
#include "usp_timeline_marker463.h"
#include <cassert>
#include <cstdio>

int main() {
  using namespace usp_timeline_marker463;
  for (int minute = 0; minute <= MINUTES_PER_DAY; ++minute) {
    const int x = home_x(minute);
    assert(x >= HOME_TRACK_X);
    assert(x + HOME_MARKER_WIDTH <= HOME_TRACK_X + HOME_TRACK_WIDTH);
    if (minute > 0) assert(x >= home_x(minute - 1));
  }
  const int old_last_pixel = 18 + 360 * 1439 / 1440;
  assert(old_last_pixel + HOME_MARKER_WIDTH > 18 + HOME_TRACK_WIDTH);
  assert(home_x(-1) == 18 && home_x(0) == 18);
  assert(home_x(720) == 197);
  assert(home_x(1439) == 375 && home_x(1440) == 375);
  std::printf("%d %d %d\n", HOME_TRACK_X, HOME_TRACK_WIDTH,
              HOME_MARKER_WIDTH);
}
"""


def body(text, script):
    """Return one script definition without reading the next script."""
    block = text.split(f"  - id: {script}\n", 1)[1]
    return block.split("\n  - id: ", 1)[0]


def visible_paint(text):
    """Require the guard after the delay and before taking the snapshot."""
    panels = {
        "refresh_dashboard_outage_ui": "page_home",
        "refresh_outage_ui": "page_power",
    }
    for script, page in panels.items():
        paint = body(text, script)
        fields = (
            "- delay: 1ms", "return id(lcd_navigation_ready);",
            "lvgl.page.is_showing:", f"id: {page}", "          - lambda: |-",
            "id(outage_client).power_view_frame()",
        )
        offsets = [paint.index(field) for field in fields]
        assert list(offsets) == sorted(offsets)
    home = body(text, "refresh_dashboard_outage_ui")
    assert "usp_timeline_marker463::home_x(minute)" in home
    assert "usp_lcd_navigation::hidden(marker, !show);" in home
    assert "script.execute: refresh_outage_ui" in body(text, "localize_page_power")
    assert "script.execute: refresh_dashboard_outage_ui" in body(
        text, "refresh_dashboard_ui")


def widget_property(text, name, property_name):
    """Read geometry from the precise widget used in the candidate."""
    widget = text.split(f"id: {name}\n", 1)[1].splitlines()[:6]
    pattern = rf"^\s+{property_name}: (\d+)$"
    return next(int(match[1]) for line in widget
                if (match := re.fullmatch(pattern, line)))


def native_geometry():
    """Check the actual marker formula for every minute."""
    with TemporaryDirectory(prefix="usp-outage-marker463-") as folder:
        exe = Path(folder) / "check"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I",
             str(ROOT / "include"), "-x", "c++", "-", "-o", str(exe)],
            input=MODEL, text=True, check=True, timeout=45,
        )
        data = subprocess.check_output([str(exe)], text=True, timeout=10)
    return tuple(map(int, data.split()))


def main():
    """Check source routing and geometry without contacting a panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=SOURCE)
    args = parser.parse_args()
    text = args.config.read_text()
    visible_paint(text)
    properties = (
        ("dashboard_outage_base", "x"),
        ("dashboard_outage_base", "width"),
        ("dashboard_now_marker", "width"),
    )
    actual = tuple(widget_property(text, widget, prop)
                   for widget, prop in properties)
    assert actual == native_geometry()
    logger.info("Visible outage PASS, Home marker bounds at 1441 positions")


if __name__ == "__main__":
    main()
