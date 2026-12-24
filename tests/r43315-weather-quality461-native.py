#!/usr/bin/env python3
"""Check compact outdoor status against the Weather view and candidate YAML."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / (
    "firmware/ukraine-status-panel-weather-quality-preview-0.115.461-dev.yaml"
)
MODEL = r"""
#include "usp_weather_quality461.h"
#include "usp_weather_view.h"
#include "usp_room_ui_text.h"

#include <cassert>
#include <cstdio>

struct Snapshot {
  std::string city = "Kyiv";
  std::string country = "Ukraine";
  std::string updated_time = "2026-11-20T13:00";
  bool valid = true;
  bool stale_latched = false;
  bool fetch_ok = true;
  float temperature_c = 4.0f;
  float apparent_temperature_c = 1.0f;
  unsigned weather_code = 61;
  unsigned humidity_percent = 70;
  float wind_kmh = 10.0f;
};

int main() {
  for (unsigned lang = 0; lang < 3; ++lang) {
    const auto caption = usp_room_ui_text::label(
        lang, usp_room_ui_text::Label::OUTDOOR);
    std::printf("caption\t%u\t%s · Open-Meteo\n", lang, caption);
    for (unsigned flags = 0; flags < 8; ++flags) {
      Snapshot current;
      current.valid = flags & 1;
      current.stale_latched = flags & 2;
      current.fetch_ok = flags & 4;
      const auto cell = usp_weather_quality461::presentation(
          current.valid, current.stale_latched, current.fetch_ok, lang);
      usp_weather_view::WeatherView weather;
      weather.language = lang;
      usp_weather_view::current(current, weather);
      assert(cell.text == weather.status);
      assert(cell.color == weather.status_color);
      assert((cell.color == 0x4ADE80) == (flags == 5));
      std::printf("status\t%u\t%s\n", lang, cell.text.c_str());
      if (flags == 1)
        std::printf("old\t%u\tOpen-Meteo · %s\n", lang, cell.text.c_str());
    }
  }
  const auto cached = usp_weather_quality461::presentation(true, false, false, 2);
  assert(cached.text == "Last cached data" && cached.color == 0xFACC15);
}
"""


def section(text, name, next_name):
    """Select one script by exact definition boundaries."""
    start = text.index(f"  - id: {name}\n")
    end = text.index(f"\n  - id: {next_name}\n", start)
    return text[start:end]


def routes(text):
    """Require that both compact screens use the same presentation output."""
    room = section(text, "refresh_room_current_ui", "refresh_room_sensor_ui")
    clock_start = text.index("          const auto quality = "
                             "usp_weather_quality461::presentation(",
                             text.index("  - id: refresh_clock_context\n"))
    clock = text[clock_start:clock_start + 1600]
    for part, label in [(room, "room_outdoor_status"),
                        (clock, "clock_weather_status")]:
        assert "usp_weather_quality461::presentation(" in part
        assert f"id({label}), quality.text.c_str()" in part
        assert f"id({label}), quality.color" in part
    assert ' + " · Open-Meteo";' in room
    assert '("Open-Meteo' not in room


def measure_strings():
    """Build the actual helper; report the strings used for glyph checks."""
    with TemporaryDirectory(prefix="usp-weather-quality461-") as folder:
        executable = Path(folder) / "test"
        subprocess.run(
            ["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-I", str(ROOT / "include"), "-x", "c++", "-", "-o",
             str(executable)],
            input=MODEL, text=True, check=True, timeout=40,
        )
        return subprocess.check_output([str(executable)], text=True, timeout=10)


def main():
    """Check weather state parity and write optional label metrics evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=SOURCE)
    parser.add_argument("--labels-out", type=Path)
    args = parser.parse_args()
    routes(args.config.read_text())
    output = measure_strings()
    assert output.count("status\t") == 24
    if args.labels_out:
        with args.labels_out.open("x") as stream:
            stream.write(output)
    logger.info("Weather quality PASS, 24 combinations in three languages")


if __name__ == "__main__":
    main()
