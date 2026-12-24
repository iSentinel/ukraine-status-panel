#!/usr/bin/env python3
"""Replay actual .468 YAML stage structure with a deterministic mock scheduler."""

import argparse
import json
from pathlib import Path
import re
import runpy

from loguru import logger

ROOT = Path(__file__).resolve().parents[2]
STATIC = runpy.run_path(str(ROOT / "tests/review468/weather-stages.py"))
DOC, SCRIPTS = STATIC["scripts"](STATIC["NEW"])
MAIN = "refresh_weather_ui"
MIRROR = "refresh_weather_fullscreen_ui"
FORECAST = "refresh_weather_forecast_ui"
PAGES = ("page_home", "page_weather", "page_weather_full",
         "page_weather_hourly", "page_weather_daily", "page_weather_details",
         "page_power")


class Replay:
    """Interpret only weather-related actions; clock and LVGL are mocked."""

    def __init__(self):
        self.page = "page_power"
        self.generation = 1
        self.current = 0
        self.forecast = 0
        self.target = 0
        self.jobs = {}
        self.writes = []
        self.step = 0

    def start(self, name):
        """Model ESPHome restart-mode by replacing the pending continuation."""
        assert SCRIPTS[name]["mode"] == "restart"
        job = self.actions(SCRIPTS[name]["then"])
        self.jobs[name] = job
        self.advance(name, job)

    def advance(self, name, job):
        """Run up to one delay; never delete another restarted instance."""
        try:
            next(job)
        except StopIteration:
            if self.jobs.get(name) is job:
                self.jobs.pop(name)

    def tick(self):
        """Advance every pending sequence once in stable order."""
        self.step += 1
        for name, job in list(self.jobs.items()):
            if self.jobs.get(name) is job:
                self.advance(name, job)

    def drain(self):
        """Require that all mock continuations terminate."""
        for _ in range(80):
            if not self.jobs:
                return
            self.tick()
        raise AssertionError("scheduler did not drain")

    def enter(self, page):
        """Invoke the source-verified on-load route for a changed page."""
        self.page = page
        if page in PAGES[:3]:
            self.start(MAIN)
        elif page in PAGES[3:6]:
            self.start(FORECAST)

    def observe(self):
        """Model a new on_update event, preserving latest forecast routing."""
        self.generation += 1
        self.start(MAIN)
        if self.page in PAGES[3:6]:
            self.start(FORECAST)

    def write(self, expected, generation, target):
        """Disallow hidden-page or zero-generation writes."""
        assert self.page == expected, (self.page, expected, target)
        assert generation > 0, target
        self.writes.append((self.step, expected, generation, target))

    def actions(self, items):
        """Follow page guards and actual yield boundaries in the parsed YAML."""
        for action in items:
            kind, value = next(iter(action.items()))
            if kind == "delay":
                assert value == "1ms"
                yield
            elif kind == "if":
                page = value["condition"]["lvgl.page.is_showing"]["id"]
                if self.page == page:
                    yield from self.actions(value["then"])
            elif kind == "script.stop":
                assert value == MIRROR
                self.jobs.pop(value, None)
            elif kind == "script.execute":
                if value == MIRROR:
                    self.start(value)
                else:
                    assert value == "refresh_indoor_environment_ui"
            elif kind in ("lvgl.label.update", "lvgl.button.update"):
                name = value["id"]
                page = PAGES[0] if name.startswith("home_weather_") else PAGES[1]
                self.write(page, self.current, name)
            elif kind == "lambda":
                self.lambda_action(value)
            else:
                raise AssertionError(kind)

    def lambda_action(self, body):
        """Model source-bound capture and paint branches, not arbitrary C++."""
        if "weather_ui_view) = usp_weather_view::build" in body:
            self.current = self.generation
        elif "weather_forecast_target468) = 0;" in body:
            self.target = 0
        elif "weather_forecast_view) = usp_forecast_view::build" in body:
            if self.page not in PAGES[3:6]:
                return
            self.target = PAGES.index(self.page) - 2
            self.forecast = self.generation
            self.write(self.page, self.forecast, "forecast-header")
        elif body.startswith("if (!id(page_weather_full).is_showing()) return;"):
            if self.page == PAGES[2]:
                target = re.search(r"\.days\[(\d)\]", body)
                self.write(self.page, self.current,
                           "full-day-" + target[1] if target else "full-current")
        elif body.startswith("if (id(weather_forecast_target468) != "):
            check = re.match(r"if \(id\(weather_forecast_target468\) != (\d) \|\| !id\((\w+)\).is_showing\(\)\) return;", body)
            assert check is not None
            number, page = check.groups()
            if self.target == int(number) and self.page == page:
                self.write(page, self.forecast, "forecast-body")
        elif "id(weather_status_label)" in body:
            self.write(PAGES[1], self.current, "status-color")
        else:
            raise AssertionError("unmodeled lambda")


def scenario(first, second, pause, update):
    """Cover transitions at each yield and data refresh during continuation."""
    sim = Replay()
    sim.enter(first)
    for _ in range(pause):
        sim.tick()
    sim.enter(second)
    if update:
        sim.observe()
    start = len(sim.writes)
    sim.drain()
    new_writes = sim.writes[start:]
    assert all(page == second and gen == sim.generation
               for _, page, gen, _ in new_writes)
    if second in PAGES[:6]:
        assert new_writes
    else:
        assert not new_writes
    return len(sim.writes)


def main():
    """Enumerate modeled interleavings and preserve exact scope in the report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    STATIC["navigation"](DOC, SCRIPTS)
    count = writes = 0
    for first in PAGES:
        for second in PAGES:
            for pause in range(24):
                for update in (False, True):
                    writes += scenario(first, second, pause, update)
                    count += 1
    data = {"scope":"YAML-driven mock scheduler; not ESPHome/LVGL execution",
            "status":"PASS","interleavings":count,"modeled_writes":writes,
            "physical_acceptance":False,"target_timing":False}
    with args.output.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    logger.info("RV10_468_INTERLEAVING_MODEL=PASS cases={} writes={}", count, writes)


if __name__ == "__main__":
    main()
