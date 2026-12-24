"""Verify how the ESPHome candidate routes events to the visible page."""

import argparse
from pathlib import Path

import yaml
from loguru import logger


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE = ROOT / "firmware/ukraine-status-panel-review-preview-0.115.464-dev.yaml"
TABS = {"page_weather_hourly", "page_weather_daily", "page_weather_details"}


def entries(node, key):
    """Yield values of the requested action throughout one YAML subtree."""
    if isinstance(node, list):
        for item in node:
            yield from entries(item, key)
    if isinstance(node, dict):
        if key in node:
            yield node[key]
        for item in node.values():
            yield from entries(item, key)


def tab_dispatch(config, pages):
    """Check both provider delivery and refresh on every tab's normal entry."""
    event = config["usp_weather"]["on_update"]["then"]
    branches = [item["if"] for item in event if "if" in item]
    routes = [item for item in branches
              if "refresh_weather_forecast_ui" in
              list(entries(item["then"], "script.execute"))]
    assert len(routes) == 1
    targets = {item["lvgl.page.is_showing"] for item in
               routes[0]["condition"]["or"]}
    assert targets == TABS
    for tab in TABS:
        calls = list(entries(pages[tab]["on_load"], "script.execute"))
        assert calls.count("refresh_weather_forecast_ui") == 1


def check_forecast(scripts):
    """Heavy chart and card operations must follow the matching visible guard."""
    code = list(entries(scripts["refresh_weather_forecast_ui"], "lambda"))
    for page, marker in [("hourly", "usp_forecast_chart::render"),
                         ("daily", "view.day_icons[index]"),
                         ("details", "detail.hour.feels.data()")]:
        section = next(text for text in code if marker in text)
        guard = f"if (!id(page_weather_{page}).is_showing()) return;"
        assert section.index(guard) < section.index(marker)
    main = next(text for text in code if "weather_forecast_view) =" in text)
    assert main.count("id(weather_client).snapshot()") == 1
    assert "if (!hourly && !daily && !details) return;" in main
    assert "if (details) id(weather_details_view)" in main
    current = str(scripts["refresh_weather_ui"])
    assert "id(weather_forecast_view) =" not in current


def check_navigation(config, pages, scripts):
    """Cover Home entry, the periodic guard and both parent sections."""
    assert "refresh_home_time464" in list(
        entries(pages["page_home"]["on_load"], "script.execute"))
    timers = [entry for entry in config["interval"] if entry["interval"] == "1s"]
    rules = [r for t in timers for r in entries(t, "if")
             if {"script.execute": "refresh_home_time464"} in r.get("then", [])]
    assert len(rules) == 1
    assert rules[0]["condition"] == {"lvgl.page.is_showing": "page_home"}
    bar = str(scripts["refresh_lcd_navigation"])
    assert "page == 10 ? 2 : (page == 11 ? 9 : page)" in bar
    context = str(scripts["refresh_lcd_fullscreen_context"])
    assert "usp_room_period::sanitize(id(room_history_period))" in context


def main():
    """Read the real configuration without starting a server or display."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CANDIDATE)
    config = yaml.load(parser.parse_args().config.read_text(), Loader=yaml.BaseLoader)
    scripts = {item["id"]: item for item in config["script"]}
    lvgl = config["lvgl"]
    if isinstance(lvgl, list):
        lvgl = lvgl[0]
    pages = {page["id"]: page for page in lvgl["pages"]}
    tab_dispatch(config, pages)
    check_forecast(scripts)
    check_navigation(config, pages, scripts)
    logger.info("Weather routing, card guards and navigation passed")


if __name__ == "__main__":
    main()
