#!/usr/bin/env python3
"""Escrow QR423 historical sources without modifying original build proof."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/build-cache-clean-20261118"
REPORT = ROOT / ("artifacts/esphome-2026.11.0-lvgl96-preview450-"
                 "20261119/qr423-historic-gap-forensics.json")
DEST = BASE / "qr423-six-source-escrow-20261119"
BACKUPS = {
    "components/usp_alarm/alarm_manager.cpp":
        "artifacts/review433-alarm-nvs-20261118/prechange/alarm_manager.cpp",
    "components/usp_neptun/neptun_alert_parser.cpp":
        "artifacts/review433-neptun-schema-20261117/prechange/"
        "neptun_alert_parser.cpp",
    "components/usp_neptun/neptun_client.cpp":
        "artifacts/review433-neptun-freshness-20261117/prechange/"
        "neptun_client.cpp",
    "components/usp_optional_sht4x/optional_sht4x.cpp":
        "artifacts/review433-weather-room-preview-20261118/r2/before/"
        "components/usp_optional_sht4x/optional_sht4x.cpp",
    "components/usp_outage/outage_client.cpp":
        "artifacts/review433-outage-frame-20261118/prechange/outage_client.cpp",
    "components/usp_shelly_em/shelly_em_client.cpp":
        "artifacts/review-fixes-20261116/before/components/"
        "usp_shelly_em/shelly_em_client.cpp",
}


def digest(path: Path) -> str:
    """Compute the exact SHA256 for each unchanged file."""
    return sha256(path.read_bytes()).hexdigest()


def expected() -> dict:
    """Derive pins only from the already sealed forensic observation."""
    data = json.loads(REPORT.read_text())
    if data["status"] != "QR423_ORIGINAL_GRAPH_NOT_REPRODUCED_RELEASE_NO_GO":
        raise ValueError("Historical QR423 report status changed")
    pins = {row["relative_path"]: row["historical_reference_sha256"]
            for row in data["generated_cpp_mismatches"]}
    if len(pins) != 6 or set(pins) != set(BACKUPS):
        raise ValueError("Unexpected QR423 source count or identity")
    return pins


def verify_backups(pins: dict) -> None:
    """Reject missing or changed historical files before copying any."""
    for relative, name in BACKUPS.items():
        source = ROOT / name
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Missing historical source: {name}")
        if digest(source) != pins[relative]:
            raise ValueError(f"QR423 historical hash mismatch: {name}")


def save(directory: Path, pins: dict) -> dict:
    """Preserve exact historical paths in a separate immutable copy."""
    directory.mkdir(parents=True, exist_ok=False)
    records = []
    for relative, name in BACKUPS.items():
        copy = directory / "sources" / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, copy)
        if digest(copy) != pins[relative]:
            raise ValueError(f"Copied QR423 source altered: {relative}")
        records.append({"path": relative, "origin": name,
                        "sha256": pins[relative], "size": copy.stat().st_size})
    return {"timestamp": datetime.now().astimezone().isoformat(),
            "status": "SIX_ORIGINAL_QR423_SOURCES_ESCROWED_NINJA_MISSING",
            "forensics_sha256": digest(REPORT), "files": records,
            "count": len(records), "original_ninja_index_found": False,
            "release_go": False, "ota_attempts": 0}


def main() -> None:
    """Copy six source originals but never reclassify the QR423 gate."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEST)
    args = parser.parse_args()
    target = args.output_dir.resolve()
    if target.exists() or not target.parent.is_dir():
        parser.error("Provide a new directory with an existing parent")
    pins = expected()
    verify_backups(pins)
    receipt = save(target, pins)
    (target / "manifest.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    logger.info("QR423_SOURCE_ESCROW=PASS count={} Ninja=missing release=NO_GO",
                receipt["count"])


if __name__ == "__main__":
    main()
