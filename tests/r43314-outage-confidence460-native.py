#!/usr/bin/env python3
"""Verify Home and Power next-change text against the same confidence flag."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / (
    "firmware/ukraine-status-panel-outage-confidence-preview-0.115.460-dev.yaml"
)
TEST = r"""
#include "usp_outage_next460.h"
#include <array>
#include <cassert>
#include <cstring>
#include <iterator>

struct Slot { int type, start_min, end_min; };
struct Timeline {
  bool valid = true;
  bool confirmed = true;
  std::array<Slot, 3> slots{{{3, 420, 450}, {2, 480, 540}, {2, 1380, 1440}}};
  size_t count = slots.size();
};
struct View { Timeline timeline; };

int main() {
  View view;
  using namespace usp_outage_next460;
  for (unsigned lang = 0; lang < 3; ++lang) {
    const std::string unconfirmed = usp_power_timeline::legend(lang, 3);
    for (int minute = 0; minute < 1440; ++minute) {
      view.timeline.confirmed = false;
      assert(home(view.timeline, minute, lang) == unconfirmed);
      assert(power(view, minute, lang).find(unconfirmed) != std::string::npos);
      view.timeline.confirmed = true;
      assert(power(view, minute, lang)
             == usp_power_atomic_text457::next(view, minute, lang));
    }
    assert(home(view.timeline, 419, lang)
           == usp_ui_i18n::compact_relative_change(1, lang));
    assert(home(view.timeline, 420, lang)
           == usp_ui_i18n::compact_relative_change(30, lang));
    assert(home(view.timeline, 1439, lang)
           == usp_ui_i18n::compact_relative_change(1, lang));
    assert(home(view.timeline, -1, lang) == "--");
    assert(home(view.timeline, 1440, lang) == "--");
    view.timeline.count = 0;
    assert(home(view.timeline, 600, lang)
           == usp_ui_i18n::compact_outage_no_changes(lang));
    view.timeline.confirmed = false;
    assert(home(view.timeline, 600, lang) == unconfirmed);
    view.timeline.valid = false;
    assert(home(view.timeline, 600, lang) == "--");
    assert(power(view, 600, lang).find("--") != std::string::npos);
    view.timeline = Timeline{};
  }
  view.timeline.confirmed = false;
  assert(usp_power_atomic_text457::next(view, 450, 2) == "Next: 08:00-09:00");
  assert(power(view, 450, 2) == "Next: Unconfirmed");
}
"""


def check_routes(source):
    """Require Home and Power to render from the same snapshot confidence."""
    text = source.read_text()
    start = text.index("  - id: refresh_dashboard_outage_ui\n")
    end = text.index("\n  - id: refresh_dashboard_history_ui\n", start)
    home = text[start:end]
    start = text.index("  - id: refresh_outage_ui\n")
    end = text.index("\n  - id: refresh_history_ui\n", start)
    power = text[start:end]
    assert home.count("id(outage_client).power_view_frame()") == 1
    assert power.count("id(outage_client).power_view_frame()") == 1
    # Since .483 the texts also look at tomorrow; they start from these ones.
    assert any(f"{name}::home(view{end}, minute, lang)" in home for name, end in
               (("usp_outage_next460", ".timeline"), ("usp_outage_ahead", "")))
    assert any(f"{name}::power(view, minute, lang)" in power for name in
               ("usp_outage_next460", "usp_outage_ahead"))
    assert "view.timeline.confirmed" in home and "view.timeline.confirmed" in power
    assert "power_now(minute)" in power


def main():
    """Run actual helper tests without reaching a device or weather provider."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CANDIDATE)
    args = parser.parse_args()
    check_routes(args.config)
    with TemporaryDirectory(prefix="usp-outage-confidence-") as folder:
        exe = Path(folder) / "test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(ROOT / "include"), "-x", "c++", "-", "-o", str(exe)],
            input=TEST, text=True, check=True, timeout=40,
        )
        subprocess.run([str(exe)], check=True, timeout=10)
    logger.info("Outage confidence PASS, 1440 minutes, three languages")


if __name__ == "__main__":
    main()
