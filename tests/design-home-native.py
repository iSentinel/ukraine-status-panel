#!/usr/bin/env python3
"""Check Home screen helpers: region strip (E1) and alert list (E4).

The test builds a small C++ program on this computer. It uses:
  * include/usp_design_region_strip.h and usp_design_alert_list.h as they are,
  * HistoryStore::threat_since() and event_at_() copied from
    components/usp_history/history_store.cpp at test time.

It checks texts in UA/RU/EN, colours per level, duration wording, how the
start of a still running alert is found in the saved history, and the order
and overflow rules of the alert list.

Example:
    python3 tests/design-home-native.py
"""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "components/usp_history/history_store.cpp"
CHECKS = ROOT / "tests/design-home-native.cpp"
METHODS = ("threat_since", "event_at_")

# Minimal stand-in for history_store.h: same event layout, no ESPHome parts.
PREFIX = r'''
#include <cstddef>
#include <cstdint>
namespace esphome { namespace usp_history {
static constexpr size_t HISTORY_CAPACITY = 32;
enum class EventType : uint8_t { ENERGY = 1, THREAT = 2, SCHEDULE = 3 };
struct HistoryEvent {
  uint32_t epoch{0}; uint16_t region{0}; int16_t value{0}; int16_t aux{0};
  uint8_t type{0}; uint8_t flags{0};
};
struct HistoryBlob {
  uint16_t count{0}; uint16_t head{0};
  HistoryEvent events[HISTORY_CAPACITY]{};
};
class HistoryStore {
 public:
  uint32_t threat_since(uint16_t region) const;
  void push(EventType type, uint16_t region, int value, uint32_t epoch) {
    HistoryEvent event{};
    event.type = static_cast<uint8_t>(type);
    event.region = region;
    event.value = static_cast<int16_t>(value);
    event.epoch = epoch;
    blob_.events[blob_.head] = event;
    blob_.head = (blob_.head + 1) % HISTORY_CAPACITY;
    if (blob_.count < HISTORY_CAPACITY) ++blob_.count;
  }
 protected:
  const HistoryEvent *event_at_(size_t newest_index) const;
  HistoryBlob blob_{};
};
'''
SUFFIX = "}}  // namespace esphome::usp_history\n"


def arguments():
    """Read the command line options."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--compiler", default="c++",
                        help="C++ compiler to use (default: c++)")
    return parser.parse_args()


def method(source, name):
    """Copy one complete HistoryStore method by matching its braces."""
    marker = f"HistoryStore::{name}("
    position = source.index(marker)
    start = source.rfind("\n", 0, position) + 1
    depth, end = 1, source.index("{", position) + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end] + "\n"


def program():
    """Join the stand-in, the copied methods and the checks."""
    source = SOURCE.read_text()
    body = "".join(method(source, name) for name in METHODS)
    return PREFIX + body + SUFFIX + CHECKS.read_text()


def main():
    """Build and run the check in a temporary folder."""
    args = arguments()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "check.cpp").write_text(program())
        binary = folder / "check"
        built = subprocess.run(
            [args.compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=address,undefined", "-I", str(ROOT / "include"),
             str(folder / "check.cpp"), "-o", str(binary)],
            capture_output=True, text=True, check=False)
        if built.returncode != 0:
            logger.error("Build failed:\n{}", built.stderr[-4000:])
            return built.returncode
        run = subprocess.run([str(binary)], capture_output=True, text=True,
                             check=False)
        output = (run.stdout + run.stderr).strip()
        (logger.info if run.returncode == 0 else logger.error)(output)
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
