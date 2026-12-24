#!/usr/bin/env python3
"""Verify the .468 Weather source stages and exact original label bindings."""

import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter

from loguru import logger
import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "firmware/ukraine-status-panel-ai-quota-rv08-preview-0.115.467-dev.yaml"
NEW = ROOT / "firmware/ukraine-status-panel-ai-quota-rv10-preview-0.115.468-dev.yaml"


def scripts(path):
    """Read actual YAML structure without resolving secrets or talking to ESP."""
    doc = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    return doc, {item["id"]: item for item in doc["script"]}


def actions(items, guards=()):
    """Flatten actions while retaining every enclosing page visibility gate."""
    for action in items:
        kind, value = next(iter(action.items()))
        if kind == "if":
            condition = value["condition"]
            page = condition.get("lvgl.page.is_showing", {}).get("id")
            yield from actions(value["then"], guards + ((page,) if page else ()))
        else:
            yield kind, value, guards


def updates(script):
    """Collect label/button expressions unchanged from the parent candidate."""
    return [(kind, value, guards) for kind, value, guards in actions(script["then"])
            if kind in ("lvgl.label.update", "lvgl.button.update")]


def current(old, new):
    """Assert original expressions retained and correct visible-page scope."""
    before = updates(old)
    after = updates(new)
    removed = "weather_full_attribution_label"
    assert Counter((k, json.dumps(v, sort_keys=True)) for k, v, _ in before
                   if v["id"] != removed) == Counter(
                       (k, json.dumps(v, sort_keys=True)) for k, v, _ in after)
    for _, value, guards in after:
        page = "page_home" if value["id"].startswith("home_weather_") else "page_weather"
        assert guards and all(g == page for g in guards), (value["id"], guards)
    flat = list(actions(new["then"]))
    assert flat[0][:2] == ("script.stop", "refresh_weather_fullscreen_ui")
    mirror = [g for k, v, g in flat if k == "script.execute"
              and v == "refresh_weather_fullscreen_ui"]
    assert mirror == [("page_weather_full",)]
    assert len([v for k, v, _ in flat if k == "lambda"
                and "weather_client).snapshot()" in v]) == 1
    return len(after)


def fullscreen(script):
    """Check each fullscreen stage after its own one-millisecond yield."""
    then = script["then"]
    assert len(then) == 10 and script["mode"] == "restart"
    for index in range(0, len(then), 2):
        assert then[index] == {"delay": "1ms"}
        body = then[index + 1]["lambda"]
        assert body.startswith("if (!id(page_weather_full).is_showing()) return;")
        assert "weather_ui_view" in body
        if index == 0:
            assert "render_current" in body and "weather_full_attribution_label" in body
            assert "id(weather_ui_view).language" in body
        else:
            assert f".days[{index // 2 - 1}]" in body and "render_day" in body
    return len(then) // 2


def forecast(script):
    """Require capture-page identity as well as visibility for all deferred writes."""
    assert script["mode"] == "restart"
    assert script["then"][0] == {"lambda": "id(weather_forecast_target468) = 0;"}
    flat = list(actions(script["then"]))
    lambdas = [v for k, v, _ in flat if k == "lambda"]
    assert sum("weather_client).snapshot()" in v for v in lambdas) == 1
    assert sum("weather_forecast_view) =" in v for v in lambdas) == 1
    assert sum("weather_details_view) =" in v for v in lambdas) == 1
    for page, target in (("hourly", 1), ("daily", 2), ("details", 3)):
        text = f"if (id(weather_forecast_target468) != {target} || !id(page_weather_{page}).is_showing()) return;"
        assert sum(v.startswith(text) for v in lambdas) == 1
    return 3


def navigation(doc, new):
    """Check the real page-load routes and removal of redundant mirror dispatch."""
    pages = {p["id"]: p for p in doc["lvgl"][0]["pages"]}
    assert {"script.execute": "refresh_weather_ui"} in pages["page_home"]["on_load"]
    for page, localizer in (("page_weather", "localize_page_weather"),
                            ("page_weather_full", "localize_page_weather_full")):
        assert {"script.execute": localizer} in pages[page]["on_load"]
        assert {"script.execute": "refresh_weather_ui"} in new[localizer]["then"]
    for target in ("hourly", "daily", "details"):
        assert {"script.execute": "refresh_weather_forecast_ui"} in pages[
            "page_weather_" + target]["on_load"]
    assert NEW.read_text().count("script.execute: refresh_weather_fullscreen_ui") == 1


def main():
    """Record static verification rather than claiming physical measurements."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    _, old = scripts(OLD)
    doc, new = scripts(NEW)
    count = current(old["refresh_weather_ui"], new["refresh_weather_ui"])
    full = fullscreen(new["refresh_weather_fullscreen_ui"])
    tabs = forecast(new["refresh_weather_forecast_ui"])
    navigation(doc, new)
    report = {"status": "PASS", "scope": "actual YAML static stage bindings",
              "current_widget_bindings": count, "fullscreen_stages": full,
              "forecast_guarded_tabs": tabs, "physical_acceptance": False,
              "source_sha256": hashlib.sha256(NEW.read_bytes()).hexdigest()}
    with args.output.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    logger.info("RV10_468_STATIC=PASS current={} fullscreen={} tabs={}", count, full, tabs)


if __name__ == "__main__":
    main()
