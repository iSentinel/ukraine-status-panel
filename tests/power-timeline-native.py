#!/usr/bin/env python3
"""Check the Power marker coordinates, confidence colors and legend."""
import argparse
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml"


def check_layout(source):
    """The 24-hour labels, outline and legend stay inside the Power panel."""
    start = source.index("id: lcd_power_lower_panel\n")
    end = source.index("id: i18n_046\n", start)
    power = source[start:end]
    marker = power.index("id: power_now_marker\n")
    outline = power.index("id: power_now_outline\n")
    assert outline < marker
    assert "width: 7" in power[outline:marker]
    assert "bg_color: 0xFACC15" in power[marker:]
    assert re.findall(r'text: "(\d{2})"', power) == [f"{h:02}" for h in range(25)]
    bounds = re.findall(
        r"id: power_timeline_legend_\d\n\s+x: (\d+)\n\s+y: (\d+)\n"
        r"\s+width: (\d+)\n\s+height: (\d+)", power,
    )
    assert len(bounds) == 4
    previous = 0
    for x, y, width, height in (map(int, row) for row in bounds):
        assert x >= previous and x + width <= 948
        assert y >= 176 and y + height < 200
        previous = x + width
    assert "hidden(outline, !show)" in source
    assert "render_frame(frame, segments, 20, 900, frame.valid)" in source
    assert "render_frame(frame, segments, 18, 360, frame.valid)" in source
    assert source.count("background(frame.confirmed,") == 2


def check_model():
    """Exercise actual production geometry and palette against their contracts."""
    body = r'''
#include "usp_power_timeline.h"
#include <cassert>
#include <cstring>
using namespace usp_power_timeline;
int main() {
  for (int minute = 0; minute <= 1440; ++minute) {
    auto p = power_now(minute);
    assert(p.marker == std::clamp(20 + 900 * minute / 1440 - 1, 20, 917));
    assert(p.outline + 2 == p.marker && p.outline >= 18 && p.outline + 7 <= 922);
  }
  assert(power_now(-1).marker == 20 && power_now(1441).marker == 917);
  assert(background(false, POWER_GREEN) == UNCONFIRMED);
  assert(background(false, HOME_GREEN) == UNCONFIRMED);
  assert(background(true, HOME_GREEN) == HOME_GREEN);
  assert(background(true, POWER_GREEN) == POWER_GREEN);
  for (unsigned lang = 0; lang < 3; ++lang)
    for (unsigned item = 0; item < 4; ++item)
      assert(std::strlen(legend(lang, item)) > 0);
  assert(std::strlen(legend(2, 4)) == 0);
}
'''
    with TemporaryDirectory(prefix="usp-power-timeline-") as folder:
        binary = Path(folder) / "test"
        subprocess.run(
            ["g++", "-I", str(ROOT / "include"), "-std=c++17",
             "-Wall", "-Wextra", "-Werror", "-x", "c++", "-", "-o", str(binary)],
            input=body, text=True, check=True, timeout=35,
        )
        subprocess.run([str(binary)], check=True, timeout=10)


def main():
    """Run only source/model checks, without a firmware build or device access."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=os.environ.get("USP_CONFIG", DEFAULT))
    args = parser.parse_args()
    check_layout(args.config.read_text())
    check_model()
    logger.info("POWER_TIMELINE=PASS minutes=1441 legends=12 unknown=neutral")


if __name__ == "__main__":
    main()
