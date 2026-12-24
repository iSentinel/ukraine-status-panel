#!/usr/bin/env python3
"""Host model, page structure and provider projection tests for .466."""

import argparse
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[2]
NOW = 1800000000
PROJECT = runpy.run_path(str(ROOT / "scripts/ai-quota466-project.py"))["project"]


def host():
    """Run the exact candidate helper with UBSan, never on the device."""
    with TemporaryDirectory(prefix="usp-ai466-host-") as tmp:
        binary = Path(tmp) / "test"
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-I", str(ROOT / "firmware/ai466"),
                        str(ROOT / "tests/review466/quota.cpp"), "-o", str(binary)],
                       check=True, timeout=30)
        subprocess.run([str(binary)], check=True, timeout=10)


def static():
    """Check independent page routes and eight unique widgets per kind."""
    path = ROOT / "firmware/ukraine-status-panel-ai-quota-preview-0.115.466-dev.yaml"
    text = path.read_text()
    assert len(re.findall(r"^\s+id: page_ai_quota466$|^      - id: page_ai_quota466$",
                          text, re.M)) == 3
    assert re.search(r"lvgl.page.is_showing:\n\s+id: page_ai_quota466", text)
    assert re.search(r"lvgl.page.show:\n\s+id: page_ai_quota466\n\s+animation: NONE",
                     text)
    assert "action: ai_quota_window" in text
    assert "key: !secret api_encryption_key" in text
    for index in range(8):
        for kind in ("value", "fill", "status"):
            assert text.count(f"id: ai466_{kind}_{index}\n") == 1


def window(used=20):
    """Return a synthetic Codex window."""
    return {"usedPercent": used, "windowDurationMins": 300,
            "resetsAt": NOW + 3600}


def projection():
    """Check both source formats and reject ambiguous provider pools."""
    codex = {"result": {"rateLimits": {"primary": window()}}}
    rows = PROJECT(codex, "codex", NOW, NOW)
    assert rows[0]["remaining_percent"] == 80 and len(rows) == 1
    claude = {"rate_limits": {"five_hour": {"used_percentage": 37},
                              "seven_day": {"used_percentage": 80}}}
    rows = PROJECT(claude, "claude", NOW, NOW)
    assert [r["remaining_percent"] for r in rows] == [63, 20]
    assert [r["window_minutes"] for r in rows] == [300, 10080]
    pools = {"rateLimitsByLimitId": {"a": {"primary": window()},
                                   "b": {"primary": window(75)}}}
    assert PROJECT(pools, "codex", NOW, NOW, "b")[0]["remaining_percent"] == 25
    negatives = [
        (pools, "codex", NOW, None), (pools, "codex", NOW, "c"),
        (codex, "codex", NOW - 901, None),
        (codex, "codex", NOW + 31, None), ({}, "claude", NOW, None),
        ({"rateLimits": {"primary": window(101)}}, "codex", NOW, None),
        ({"rateLimits": {"primary": window(True)}}, "codex", NOW, None),
        ({"rateLimits": {"primary": window(float("nan"))}}, "codex", NOW, None),
        ({"rateLimits": {"primary": {**window(), "windowDurationMins": 0}}},
         "codex", NOW, None),
        ({"rateLimits": {"primary": {**window(), "resetsAt": NOW - 1}}},
         "codex", NOW, None),
    ]
    for raw, provider, observed, pool in negatives:
        try:
            PROJECT(raw, provider, observed, NOW, pool)
        except (ValueError, TypeError):
            continue
        raise AssertionError("Bad provider projection accepted")
    return len(negatives)


def main():
    """Run offline checks without account access or firmware installation."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    host()
    static()
    count = projection()
    logger.info("AI466_NATIVE=PASS host=1 static=1 projection_positive=3 "
                "projection_negative={} network=0 ota=0", count)


if __name__ == "__main__":
    main()
