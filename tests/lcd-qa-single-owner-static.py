#!/usr/bin/env python3
"""Guard QA LCD counters against accidental cross-task access."""

import argparse
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
LVGL = ROOT / "prototypes/lcd-next/esp_component/lvgl"
YAML = ROOT / "firmware/ukraine-status-panel-lcd-health-stage-qa.yaml"
FIELDS = ("handlers", "attempted_renders", "completed_renders",
          "missing_ready", "slow_handlers", "max_handler_ms")


def verify_ownership(header, cpp):
    """Require single LVGL loop writer and value-copy QA getter."""
    loop = cpp.split("void LvglComponent::loop() {", 1)[-1]
    if len(loop) == len(cpp):
        raise ValueError("Missing LVGL main loop")
    loop = loop.split("void LvglComponent::log_refresh_profile_()", 1)[0]
    writer = cpp.split("void LvglComponent::log_refresh_profile_() {", 1)
    if len(writer) != 2:
        raise ValueError("Missing refresh profile owner")
    if loop.count("this->log_refresh_profile_();") != 1:
        raise ValueError("LCD counters must run in LVGL loop")
    if cpp.count("this->refresh_health_.observe(sample);") != 1:
        raise ValueError("LCD counter writer changed")
    if "this->refresh_health_.observe(sample);" not in writer[1]:
        raise ValueError("LCD counter writer outside LVGL owner")
    if header.count("return this->refresh_health_.current();") != 1:
        raise ValueError("Getter must copy the current snapshot")
    if "qa_refresh_health() const" not in header:
        raise ValueError("Getter must be read-only")
    if "xTaskCreate" in loop or "std::thread" in loop:
        raise ValueError("Unexpected loop worker creation")


def verify_polling(yaml_text, header_text):
    """Require read-only template sensors with bounded polling."""
    for field in FIELDS:
        ident = "qa_lcd_" + field
        if yaml_text.count("id: " + ident + "\n") != 1:
            raise ValueError("Missing or repeated QA LCD entity")
        if yaml_text.count("qa_refresh_health()." + field) != 1:
            raise ValueError("Missing or repeated QA getter call")
    if yaml_text.count("update_interval: 15s") != len(FIELDS):
        raise ValueError("Unbounded QA LCD polling")
    if yaml_text.count("entity_category: diagnostic") != len(FIELDS):
        raise ValueError("QA LCD entities must be diagnostic")
    for forbidden in ("xTaskCreate", "std::thread", "asyncio",
                      "lv_timer_handler(", "refresh_health_.observe"):
        if forbidden in yaml_text:
            raise ValueError("Forbidden asynchronous QA polling")
    if "refresh_health_.current()" not in header_text:
        raise ValueError("Missing value-copy implementation")


def test_mutations(header, cpp, yaml_text):
    """Reject a second writer, extra getter and async task."""
    def must_reject(callback):
        """All unsafe synthetic source changes must be detected."""
        try:
            callback()
        except ValueError:
            return
        raise AssertionError("Unsafe ownership mutation was accepted")

    must_reject(lambda: verify_ownership(
        header, cpp.replace("this->refresh_health_.observe(sample);",
                            "this->refresh_health_.observe(other);")))
    must_reject(lambda: verify_ownership(
        header, cpp.replace("this->log_refresh_profile_();", "")))
    must_reject(lambda: verify_ownership(
        header.replace("qa_refresh_health() const", "qa_refresh_health()"),
        cpp))
    must_reject(lambda: verify_polling(
        yaml_text.replace("update_interval: 15s", "update_interval: never",
                          1), header))
    must_reject(lambda: verify_polling(yaml_text + "\nxTaskCreate(", header))


def main():
    """Check staged sources only; never connect or modify hardware."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    header = (LVGL / "lvgl_esphome.h").read_text()
    cpp = (LVGL / "lvgl_esphome.cpp").read_text()
    yaml_text = YAML.read_text()
    verify_ownership(header, cpp)
    verify_polling(yaml_text, header)
    test_mutations(header, cpp, yaml_text)
    logger.info("LCD_QA_SINGLE_OWNER_STATIC=PASS mutations=5 source_only")


if __name__ == "__main__":
    main()
