#!/usr/bin/env python3
"""Check the "Data Sources" text of the Web page.

Needs g++. Runs the text rules on this computer and checks that the profile
asks every source.
"""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)
RULES = """
#include "usp_source_report.h"
#include <cassert>
using namespace usp_source_report;
int main() {
  assert(classify(false, true, false, true) == State::OFF);
  assert(classify(true, false, true, true) == State::NONE);
  assert(classify(true, true, true, true) == State::OLD);
  assert(classify(true, true, false, false) == State::RETRY);
  assert(classify(true, true, false, true) == State::FRESH);
  assert(age(59, 0) == "59 с" && age(60, 1) == "1 мин");
  assert(age(7200, 2) == "2 h");
  std::string report;
  add(&report, "A", State::FRESH, "5 s", 2);
  add(&report, "B", State::NONE, "never shown", 2);
  assert(report == "A: up to date · 5 s\\nB: no data");
}
"""


def check_rules() -> None:
    """Build and run the C++ checks."""
    with TemporaryDirectory(prefix="usp-source-report-") as folder:
        program = Path(folder) / "check"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I",
             str(ROOT / "include"), "-x", "c++", "-", "-o", str(program)],
            input=RULES, text=True, check=True, timeout=60)
        subprocess.run([str(program)], check=True, timeout=10)


def check_profile() -> None:
    """Every outside source has its line."""
    text = PROFILE.read_text(encoding="utf-8")
    start = text.index("    id: web_data_sources\n")
    block = text[start:text.index("WEB_RUNTIME_END: data-sources", start)]
    for source in ("neptun_client", "weather_client", "outage_client",
                   "fuel_client", "shelly_em_client"):
        assert f"id({source})" in block, source
    # The Web page cannot show "unknown" for these, so they stay off it.
    start = text.index("WEB_RUNTIME_BEGIN: automation-sensors")
    block = text[start:text.index("WEB_RUNTIME_END: automation-sensors")]
    assert block.count("invalidate_state()") == 2
    assert "sorting_group_id" not in block


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    check_rules()
    check_profile()
    logger.info("SOURCE_REPORT=PASS")
