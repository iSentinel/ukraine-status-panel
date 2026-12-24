#!/usr/bin/env python3
"""Run bounded cross-screen software smoke without declaring firmware GO."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ("firmware/ukraine-status-panel-outage-redraw-"
                 "r2-source-0.115.433-dev.yaml")
MANIFEST = ROOT / ".work-state/active-firmware-release.json"
CHECKS = (
    ("home", "home-text-delivery-static.py"),
    ("home-cache", "home-cache-freshness-static.py"),
    ("map", "map-page-text-catalog-native.py"),
    ("map-watch", "fullscreen-region-watch-native.py"),
    ("power", "power-timeline-native.py"),
    ("weather", "weather-view-native.py"),
    ("room", "room-weather-quality-native.py"),
    ("clock", "alarm-controls-text-catalog-native.py"),
    ("history", "history-persistence-native.py"),
    ("spotify", "spotify-playback-model-native.py"),
    ("spotify-artwork", "spotify-artwork-lcd-native.py"),
    ("settings", "settings-change-feedback-native.py"),
    ("settings-sound", "settings-sound-titles-native.py"),
    ("navigation", "swipe-navigation-native.py"),
    ("translation", "navigation-text-catalog-native.py"),
    ("ota-readiness", "ota-readiness-static.py"),
)


def digest(path: Path) -> str:
    """Hash a local file without external service access."""
    return sha256(path.read_bytes()).hexdigest()


def validate_inputs() -> str:
    """Require the active source to match its release-manifest pin."""
    manifest = json.loads(MANIFEST.read_text())
    current = digest(SOURCE)
    if current != manifest["source"]["sha256"]:
        raise ValueError("Source does not match release manifest")
    if manifest["production"]["sha256"] == current:
        raise ValueError("This run must use a source-only candidate")
    return current


def run_one(category: str, name: str, directory: Path) -> dict:
    """Record one bounded test with a private, SHA-sealed log."""
    script = ROOT / "tests" / name
    if not script.is_file():
        raise FileNotFoundError(script)
    output = directory / f"{category}.private.log"
    started = monotonic()
    with output.open("xb") as stream:
        try:
            result = subprocess.run(
                [sys.executable, str(script)], cwd=ROOT,
                stdout=stream, stderr=subprocess.STDOUT,
                timeout=150, check=False)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
    elapsed = round(monotonic() - started, 2)
    status = "PASS" if code == 0 else "FAIL"
    logger.info("{} {} {} exit={} sec={}", category, name,
                status, code, elapsed)
    return {"category": category, "test": name, "status": status,
            "exit": code, "seconds": elapsed, "log_sha256": digest(output)}


def report(directory: Path, source_hash: str, outcomes: list) -> dict:
    """Never conflate partial cross-screen tests with full acceptance."""
    historical = ROOT / ("artifacts/build-cache-clean-20261118/"
                         "qr423-historical-audit.json")
    qa = json.loads(historical.read_text())
    if qa["status"] != "HISTORIC_QR423_GRAPH_NOT_REPRODUCED":
        raise ValueError("Historical QA status unexpected")
    accepted = sum(item["status"] == "PASS" for item in outcomes)
    status = "PARTIAL_PASS_FULL_NO_GO" if accepted == len(outcomes) else "FAIL"
    return {"stage": "R433-17", "status": status,
            "timestamp": datetime.now().astimezone().isoformat(),
            "source_sha256": source_hash, "tests": outcomes,
            "passed": accepted, "total": len(outcomes),
            "failed": len(outcomes) - accepted,
            "historical_full_qa": "NO_GO_QR423_NINJA",
            "r43308_hardware": "OPEN",
            "device_ota_attempts": 0, "release_go": False}


def main() -> None:
    """Require an explicit artifact directory and provide --help."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    directory = args.output_dir
    directory.mkdir(parents=True, exist_ok=True)
    result = directory / "r43317-smoke.json"
    if result.exists():
        raise FileExistsError(result)
    sha = validate_inputs()
    outcomes = [run_one(category, name, directory)
                for category, name in CHECKS]
    record = report(directory, sha, outcomes)
    result.write_text(json.dumps(record, indent=2,
                                 ensure_ascii=False) + "\n")
    logger.info("R43317_SMOKE_SUMMARY={} pass={} fail={} release=NO_GO",
                record["status"], record["passed"], record["failed"])
    if record["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
