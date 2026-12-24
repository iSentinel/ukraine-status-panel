#!/usr/bin/env python3
"""Check that every name on the Web page has a Ukrainian and Russian text.

Reads the profile and the Web UI source, changes nothing. Prints the names
without a translation and stops with an error when there are any.
"""

import argparse
import json
from pathlib import Path
import re

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / (
    "firmware/ukraine-status-panel-features-preview-0.115.483-dev.yaml"
)
WEB_UI = ROOT / "firmware/webui/usp-web-ui.src.js"
# These are translated by a rule in the page, not by the list.
BY_RULE = re.compile(
    r"^(Alarm [123] (Time|Enabled|Repeat)|Shelly L[123] (Voltage|Current|"
    r"Active Power|Apparent Power|Power Factor|Frequency))$"
)


def shown_names(profile: str) -> set[str]:
    """Names of the entities that have a place on the Web page."""
    names = set()
    for block in re.split(r"\n  - (?=platform: )", profile):
        name = re.search(r'\n    name: "([^"]+)"', block)
        if name and "sorting_group_id:" in block:
            names.add(name[1])
    return names


def translated_names(source: str) -> set[str]:
    """English names from the list of translations."""
    names = {json.loads(f'"{name}"') for name in
             re.findall(r'^\s*\["((?:[^"\\]|\\.)*)","', source, re.M)}
    # Some names are kept in a constant because the page uses them twice.
    for constant in re.findall(r'^\s*\[([A-Z_]+),"', source, re.M):
        value = re.search(rf'^const {constant} = "([^"]+)";', source, re.M)
        if value:
            names.add(value[1])
    return names


def main() -> None:
    """Compare both lists."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    names = shown_names(PROFILE.read_text(encoding="utf-8"))
    assert len(names) > 50, "The profile could not be read"
    known = translated_names(WEB_UI.read_text(encoding="utf-8"))
    missing = sorted(name for name in names - known if not BY_RULE.match(name))
    if missing:
        raise SystemExit(f"No translation: {missing}")
    logger.info("WEB_UI_LABELS=PASS names={}", len(names))


if __name__ == "__main__":
    main()
