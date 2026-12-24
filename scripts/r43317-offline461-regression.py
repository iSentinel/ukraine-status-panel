#!/usr/bin/env python3
"""Run exact .461 offline UI and lineage checks, preserving every outcome."""

import argparse
from datetime import datetime
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "firmware/ukraine-status-panel-weather-quality-preview-0.115.461-dev.yaml"
MAIN = ROOT / ("firmware/.esphome/.esphome/build/"
               "usp-weather-quality-preview-0-115-461/src/main.cpp")
LVGL = ROOT / ("firmware/.esphome/.espressif/service_d92d8f1e/"
               "lvgl__lvgl_9.6.0_d5e723db")
FROZEN = ROOT / "artifacts/review433-weather-quality461-20261120/frozen-461"
PINS = {
    CFG: "c72b491264030ffcd2224adbe311757f1b4a96749b1761d2990acf9483347989",
    MAIN: "47dd4c8003ce6328589da313a31e071d4fcb6f58d21af55f5baaa6e5add09978",
    FROZEN / "build-evidence.json":
        "144b4d82d28ae516ca6e521e5da7aeaa5a75a25f32be399a3c4591128684e05d",
    FROZEN / "firmware.ota.bin":
        "39434137dd66816b9a21253b8fa149e09b92d59e4a9365e26216f0f1b12cab5d",
}


def digest(path):
    """Hash a regular file without increasing memory with file size."""
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def check_pins():
    """Never continue with changed firmware inputs."""
    for path, expected in PINS.items():
        if digest(path) != expected:
            raise ValueError("Firmware input changed: " + path.name)


def cases(output):
    """Use dedicated .461 arguments and classify inherited host checks."""
    exact = [
        ("r43314-outage-confidence460-native", ["--config", str(CFG)]),
        ("r43315-weather-quality461-native", ["--config", str(CFG)]),
        ("settings-change-feedback-native", ["--config", str(CFG)]),
        ("room-weather-quality-native", ["--config", str(CFG),
          "--component", str(MAIN.parent / "esphome/components/usp_optional_sht4x")]),
    ]
    for name in ("settings", "weather", "power"):
        exact.append((name + "-touch-lvgl-native", [
            "--source-yaml", str(CFG), "--lvgl-root", str(LVGL)]))
    exact.extend([
        ("weather-label-width-generated", ["--source-yaml", str(CFG),
          "--main-cpp", str(MAIN), "--output", str(output / "glyphs.json")]),
        ("r43317-frozen461-release-native", []),
        ("review433-readiness461-native", []),
    ])
    shared = [
        ("lcd-navigation-lvgl-native", ["--lvgl-root", str(LVGL)]),
        ("room-aggregate-history-native", []),
        ("weather-view-native", []),
        ("spotify-artwork-retention-native", []),
        ("optional-sht4x-state-model", []),
        ("shelly-pro3em-powerloss450-native", []),
        ("r43308-dma-state-sweep450-native", []),
        ("r43316-transition-release-gate-native", []),
        ("artifact-retention-native", []),
        ("regression-critical-registration-static", []),
    ]
    return [("exact461", n, a) for n, a in exact] + [
        ("shared_host", n, a) for n, a in shared] + historical()


def historical():
    """Rerun immutable lineage checks; keep known QR423 failure visible."""
    names = [
        "review433-exact453-software-gate-native",
        "r43317-consolidated453-454-native",
        "r43305-power-view-full456-native",
        "r43315-room-weather456-native",
        "r43312-power-style457-native",
        "r43317-457-generated-xtensa-native",
        "r43318-region-watch457-native",
        "r43312-room-palette458-native",
        "r43317-458-generated-xtensa-native",
        "r43313-settings458-native",
        "r43314-home-power458-native",
        "r43316-transition458-native",
        "r43317-exact458-frozen-release-gate-native",
        "r43310-deterministic-web459-native",
        "r43310-frozen459-release-native",
        "review433-readiness459-native",
        "firmware-423-ninja-header-index-native",
    ]
    return [("lineage", name, []) for name in names]


def run_case(output, group, name, args):
    """Save elapsed time, exit status, exact test SHA and private log."""
    file = ROOT / "tests" / (name + ".py")
    log = output / (name + ".private.log")
    env = dict(os.environ)
    for key in ("USP_CONFIG", "USP_ADDRESS", "USP_RUN_LIVE", "USP_LVGL_BUILD_DIR"):
        env.pop(key, None)
    env.update(USP_LVGL_ROOT=str(LVGL), USP_RUN_LIVE="0", USP_RUN_BROWSER="0",
               ESPHOME_BIN="/opt/esphome-2026.11.0/bin/esphome")
    start = time.monotonic()
    with log.open("x") as stream:
        process = subprocess.run(
            ["timeout", "-k", "10s", "300s", sys.executable, str(file), *args],
            cwd=ROOT / "tests", env=env, stdout=stream,
            stderr=subprocess.STDOUT, check=False)
    elapsed = round(time.monotonic() - start, 3)
    status = "PASS" if process.returncode == 0 else (
        "TIMEOUT" if process.returncode in (124, 137) else "FAIL")
    logger.info("{} {} {} {}s", status, group, name, elapsed)
    return {"group": group, "name": name, "status": status,
            "exit_code": process.returncode, "duration_s": elapsed,
            "test_sha256": digest(file), "args": args,
            "log_sha256": digest(log)}


def summary(results):
    """Never treat historical or shared model checks as exact .461 UI tests."""
    totals = {}
    for label in ("exact461", "shared_host", "lineage"):
        entries = [row for row in results if row["group"] == label]
        totals[label] = {key.lower(): sum(r["status"] == key for r in entries)
                         for key in ("PASS", "FAIL", "TIMEOUT")}
        totals[label]["total"] = len(entries)
    return totals


def main():
    """Run a finite offline suite. No rebuild, live calls, deployment or OTA."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    check_pins()
    output.mkdir(mode=0o700, exist_ok=False)
    plan = cases(output)
    (output / "intent.json").write_text(json.dumps({
        "timestamp": datetime.now().astimezone().isoformat(),
        "candidate": "0.115.461-dev",
        "pins": {str(path): value for path, value in PINS.items()},
        "plan": plan, "live": False,
    }, indent=2) + "\n")
    results = []
    with (output / "results.jsonl").open("x") as stream:
        for group, name, options in plan:
            result = run_case(output, group, name, options)
            results.append(result)
            stream.write(json.dumps(result) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    check_pins()
    report = {"candidate": "0.115.461-dev", "totals": summary(results),
              "results": results, "full_legacy_regression_pass": False,
              "physical_acceptance": False, "release_go": False,
              "ota_attempts": 0, "device_writes": 0}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    logger.info("OFFLINE461_DONE totals={} release=NO_GO", report["totals"])
    return int(any(row["status"] != "PASS" for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
