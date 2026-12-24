#!/usr/bin/env python3
"""Check Room sensor quality states and forecast timestamp placement."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "firmware/ukraine-status-panel-outage-redraw-r2-source-0.115.433-dev.yaml"
TABS = ("hourly", "daily", "details")

NATIVE = r"""
#include "usp_room_sensor_health.h"
#include "usp_weather_time.h"
#include <cassert>
#include <limits>
using namespace usp_room_sensor_health;
int main() {
  assert(state(false, false, false) == State::Missing);
  assert(state(true, false, false) == State::Waiting);
  assert(state(true, true, false) == State::Live);
  assert(state(true, false, true) == State::Failed);
  assert(state(true, true, true) == State::Failed);
  assert(state(false, false, true) == State::Failed);
  assert(state(false, true, false) == State::Missing);
  assert(last_reading(2, 0) == "Last: under 1 min");
  assert(last_reading(2, 59999) == "Last: under 1 min");
  assert(last_reading(2, 60000) == "Last: 1 min");
  assert(last_reading(2, 86400000) == "Last: 1440 min");
  assert(last_reading(2, 86400001) == "Last: over 24 h");
  assert(last_reading(2, std::numeric_limits<uint64_t>::max()) == "Last: over 24 h");
  assert(last_reading(255, 180000) == last_reading(0, 180000));
  for (unsigned lang = 0; lang < 3; ++lang) {
    assert(failure(lang)[0] != 0);
    assert(last_reading(lang, 60 * 60000).find("60") != std::string::npos);
    assert(usp_weather_time::as_of("2026-11-18T07:31", lang)
           .find("18.11.2026 07:31") != std::string::npos);
    assert(usp_weather_time::as_of("", lang).find("--") != std::string::npos);
  }
}
"""


def test_native(include_dir, semantic_palette=False):
    """Check missing, retry, recovery and age formatting in the real headers."""
    source = NATIVE
    if semantic_palette:
        source += """
#include "usp_ui_room_quality_palette458.h"
namespace colors = usp_ui_room_quality_palette458;
static_assert(colors::temperature(true) == 0xFACC15);
static_assert(colors::humidity(true) == 0xFACC15);
static_assert(colors::temperature(false) == 0xF8FAFC);
static_assert(colors::humidity(false) == 0x38BDF8);
static_assert(colors::status(State::Failed) == 0xFACC15);
static_assert(colors::status(State::Waiting) == 0xFACC15);
static_assert(colors::status(State::Live) == 0x4ADE80);
static_assert(colors::status(State::Missing) == 0x91A8B2);
"""
    with tempfile.TemporaryDirectory(prefix="usp-room-sensor-health-") as tmp:
        binary = Path(tmp) / "test"
        subprocess.run(
            [
                "g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                "-I", str(include_dir), "-I", str(ROOT / "include"),
                "-x", "c++", "-", "-o", str(binary),
            ],
            input=source, text=True, check=True, timeout=30,
        )
        subprocess.run([str(binary)], check=True, timeout=10)


def check_tabs(text):
    """Check that the forecast views share the same timestamp and quality."""
    for tab in TABS:
        label = f"weather_{tab}_as_of"
        match = re.search(rf"(?m)^ +id: {label}\n((?: +[^\n]+\n){{4}})", text)
        assert match, label
        box = dict(re.findall(r"(x|y|width|height): (\d+)", match[1]))
        x, y, width, height = (int(box[key]) for key in ("x", "y", "width", "height"))
        assert x >= 418 and x + width <= 852, label
        assert y >= 46 and y + height <= 76, label
        assert f"id({label})" in text, label
        assert f"id(weather_{tab}_status)" in text, tab
    assert "weather_daily_updated" not in text
    assert "label_text(label, view.updated.c_str())" in text
    if "valid && !weather_view.stale_latched && weather_view.fetch_ok" not in text:
        start = text.index("  - id: refresh_room_current_ui\n")
        end = text.index("\n  - id: refresh_room_sensor_ui\n", start)
        room = text[start:end]
        assert "usp_weather_quality461::presentation(" in room
        assert (
            "valid, weather_view.stale_latched, weather_view.fetch_ok, lang"
            in room
        )
        assert "id(room_outdoor_status), quality.color" in room


def check_cached_colors(body):
    """Require amber cached readings in both supported Room layouts."""
    helpers = "usp_ui_room_quality_palette458::"
    for field in ("temperature", "humidity"):
        fixed = f"id(room_{field}_value), cached ? 0xFACC15"
        shared = f"id(room_{field}_value), {helpers}{field}(cached)"
        assert (shared if helpers in body else fixed) in body, field
    return helpers in body


def check_room(text, component):
    """Check that cached values stay in the room UI and never reach history."""
    script = text.split("  - id: refresh_room_sensor_ui\n", 1)[1]
    body = script.split("  - id: refresh_room_graph_ui\n", 1)[0]
    assert "if (!id(lcd_navigation_ready) || id(lcd_navigation_page) != 10) return;" in body
    assert "health == State::Failed && reading.has_value()" in body
    assert "auto *sensor = id(environment_sht4x)" in body
    assert "sensor->last_good_reading()" in body
    semantic_palette = check_cached_colors(body)
    assert "millis_64() - reading->measured_ms" in body
    assert '"--.-°C"' in body and '"--%"' in body
    assert "publish_state" not in body
    assert "last_good_reading_ = Reading{temperature, humidity, millis_64()};" in component
    reader = component.split("void OptionalSHT4XComponent::read_measurement_()", 1)[1]
    assert reader.index("if (!this->read_data") < reader.index("last_good_reading_ =")
    assert reader.index("last_good_reading_ =") < reader.index("publish_state(")
    assert component.count("last_good_reading_ =") == 1
    return semantic_palette


def main():
    """Run the host checks on the selected source and component."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=os.environ.get("USP_CONFIG", DEFAULT))
    parser.add_argument("--headers", type=Path, default=ROOT / "include")
    parser.add_argument("--component", type=Path, default=ROOT / "components/usp_optional_sht4x")
    args = parser.parse_args()
    text = args.config.read_text()
    check_tabs(text)
    component = (args.component / "optional_sht4x.cpp").read_text()
    semantic_palette = check_room(text, component)
    test_native(args.headers, semantic_palette)
    logger.info("ROOM_WEATHER_QUALITY=PASS three languages, three forecast tabs")


if __name__ == "__main__":
    main()
