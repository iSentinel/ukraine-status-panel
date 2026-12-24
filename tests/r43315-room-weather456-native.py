#!/usr/bin/env python3
"""Guard exact .456 Room/Weather quality and reject unsafe state mutations."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ("firmware/ukraine-status-panel-power-view-"
                 "full-preview-0.115.456-dev.yaml")
COMPONENT = ROOT / ("firmware/.esphome/.esphome/build/"
                    "usp-power-view-full-preview-0-115-456/src/esphome/"
                    "components/usp_optional_sht4x/optional_sht4x.cpp")
ORIGINAL = ROOT / "tests/room-weather-quality-native.py"
CONFIG_SHA = "feedcbe7ec1765d96dd0ce291b1a39b697fcdd7ff968aaf8c2009a9412398998"
COMPONENT_SHA = "3af9ee7ecdcbe99fadb0ee5bce4d7bfef4269d93cf3c7315a442dce932245526"


def original_qa():
    """Load established exact-source checks without invoking its default .433."""
    spec = importlib.util.spec_from_file_location("room456_legacy_qa", ORIGINAL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def source():
    """Reject source drift before testing the actual generated C++ component."""
    if sha256(CONFIG.read_bytes()).hexdigest() != CONFIG_SHA:
        raise ValueError("Exact .456 Room/Weather YAML source changed")
    if sha256(COMPONENT.read_bytes()).hexdigest() != COMPONENT_SHA:
        raise ValueError("Exact .456 generated SHT4X component changed")
    current = ROOT / "components/usp_optional_sht4x/optional_sht4x.cpp"
    if current.read_bytes() != COMPONENT.read_bytes():
        raise ValueError("Real optional SHT4X component not in generated tree")
    return CONFIG.read_text(), COMPONENT.read_text()


def check_cached_colors(config: str) -> None:
    """Require cached temperature and humidity to stay amber, not live green."""
    start = config.index("  - id: refresh_room_sensor_ui\n")
    end = config.index("  - id: refresh_room_graph_ui\n", start)
    room = config[start:end]
    for label in ("room_temperature_value", "room_humidity_value"):
        old = f"id({label}), cached ? 0xFACC15"
        if room.count(old) != 1:
            raise ValueError("Cached Room field no longer amber: " + label)


def negative(qa, config, component) -> int:
    """Reject changes that present unavailable or old data as healthy."""
    cases = (
        ("config", "health == State::Failed && reading.has_value()",
         "health == State::Live && reading.has_value()", "room"),
        ("config", "id(room_temperature_value), cached ? 0xFACC15",
         "id(room_temperature_value), cached ? 0x4ADE80", "room"),
        ("config", "id(room_humidity_value), cached ? 0xFACC15",
         "id(room_humidity_value), cached ? 0x4ADE80", "room"),
        ("config", '"--.-°C"', '"0.0°C"', "room"),
        ("config", "millis_64() - reading->measured_ms",
         "0", "room"),
        ("config", "label_text(label, view.updated.c_str())",
         "label_text(label, \"--\")", "tabs"),
        ("config", "valid && !weather_view.stale_latched && weather_view.fetch_ok",
         "valid", "tabs"),
        ("component", "last_good_reading_ = Reading{temperature, humidity, millis_64()};",
         "last_good_reading_ = Reading{0, 0, millis_64()};", "room"),
        ("component", "if (!this->read_data",
         "if (false && !this->read_data", "room"),
    )
    failures = 0
    for kind, old, new, method in cases:
        candidate = config if kind == "config" else component
        if candidate.count(old) != 1:
            raise ValueError("Room mutation anchor drift: " + old)
        modified = candidate.replace(old, new)
        try:
            if method == "tabs":
                qa.check_tabs(modified)
            else:
                qa.check_room(modified if kind == "config" else config,
                              modified if kind == "component" else component)
                check_cached_colors(modified if kind == "config" else config)
        except (AssertionError, ValueError, IndexError):
            failures += 1
    return failures


def main() -> None:
    """Run existing host checks and preserve real physical SHT45 as NO_GO."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    config, component = source()
    qa = original_qa()
    qa.check_tabs(config)
    qa.check_room(config, component)
    check_cached_colors(config)
    qa.test_native(ROOT / "include")
    if negative(qa, config, component) != 9:
        raise ValueError("An unsafe Room/Weather mutation was not rejected")
    logger.info("R43315_ROOM_WEATHER456=SOURCE_HOST_PASS "
                "tabs=3 languages=3 mutations=9 sht45_physical=NO_GO ota=0")


if __name__ == "__main__":
    main()
