#!/usr/bin/env python3
"""Validate frozen .450 Settings LVGL 9.6 geometry and font evidence."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/esphome-2026.11.0-lvgl96-preview450-20261119"
YAML = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
               "lvgl96-preview-0.115.450-dev.yaml")
GENERATED = ROOT / ("firmware/.esphome/.esphome/build/"
                    "usp-pro3em-esphome2026-11-lvgl96-preview-0-115-450/"
                    "src/main.cpp")


def read(path: Path) -> dict:
    """Read locally saved source-derived evidence."""
    return json.loads(path.read_text())


def require(condition: bool, message: str) -> None:
    """Fail closed when review or source evidence is contradicted."""
    if not condition:
        raise ValueError(message)


def check_artifacts(layout: dict, sections: dict, touch: dict) -> None:
    """Check 20 hit areas, six sections and measured Noto Sans captions."""
    require(layout.get("status") == "PASS"
            and layout.get("controls") == 20
            and layout.get("sections") == 6
            and layout.get("minimum_height") == 48,
            "Settings geometry receipt is incomplete")
    require(layout.get("physical_touch_tested") is False,
            "Host touch was incorrectly marked as physical")
    require(sections.get("status") == "PASS"
            and len(sections.get("captions", [])) == 18
            and len(sections.get("notes", [])) == 12
            and sections.get("physical_visual_acceptance") is False,
            "Settings multilingual labels are unqualified")
    require(touch.get("status") == "PASS"
            and touch.get("measurements") == 21
            and touch.get("source_yaml_sha256") ==
            sha256(YAML.read_bytes()).hexdigest()
            and touch.get("generated_main_sha256") ==
            sha256(GENERATED.read_bytes()).hexdigest(),
            "Settings dynamic label evidence does not match .450")


def check_runtime(result: str, sections: str) -> None:
    """Require real host LVGL pointer tests, not only static geometry."""
    markers = ("SETTINGS_TOUCH_LVGL=PASS controls=20",
               "tap_cases=200", "outside_cases=40",
               "button_drags_cancel=20", "background_swipes=20",
               "physical_touch=not_tested")
    for marker in markers:
        require(marker in result, "Missing host pointer proof: " + marker)
    for marker in ("SETTINGS_SECTIONS_LVGL=PASS",
                   "selections256", "exclusive6", "hidden_clicks0"):
        require(marker in sections, "Section activation proof missing")
    conf = (BASE / "r43313-host-lvgl96-source/lv_conf.h").read_text()
    require("LV_COLOR_FORMAT_DEFAULT LV_COLOR_FORMAT_RGB565" in conf
            and "LV_DRAW_SW_DRAW_UNIT_CNT 1" in conf,
            "Host test used the wrong LVGL color or draw-unit API")


def negative_cases(layout: dict, sections: dict,
                   touch: dict, result: str, labels: str) -> int:
    """Prove a forged success is detected without mutating saved evidence."""
    count = 0
    for key, value in (("controls", 19), ("physical_touch_tested", True)):
        fake = deepcopy(layout)
        fake[key] = value
        try:
            check_artifacts(fake, sections, touch)
        except ValueError:
            count += 1
    fake = deepcopy(touch)
    fake["source_yaml_sha256"] = "0" * 64
    try:
        check_artifacts(layout, sections, fake)
    except ValueError:
        count += 1
    try:
        check_runtime(result.replace("tap_cases=200", "tap_cases=0"), labels)
    except ValueError:
        count += 1
    require(count == 4, "Forged Settings evidence was accepted")
    return count


def main() -> None:
    """Verify already-built LVGL 9.6; never rebuild or contact the panel."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    layout = read(BASE / "r43313-settings-touch-layout450.json")
    sections = read(BASE / "r43313-settings-section-width450.json")
    touch = read(BASE / "r43313-settings-touch-width450-exact.json")
    build = BASE / "r43313-host-lvgl96-build450"
    result = (build / "result.log").read_text()
    labels = (build / "sections-result.log").read_text()
    check_artifacts(layout, sections, touch)
    check_runtime(result, labels)
    mutations = negative_cases(layout, sections, touch, result, labels)
    logger.info("R43313_SETTINGS450_LVGL96=PASS controls=20 "
                "tap_cases=200 lang=3 mutations={} physical=NO_GO ota=0",
                mutations)


if __name__ == "__main__":
    main()
