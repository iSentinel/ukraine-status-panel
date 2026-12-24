#!/usr/bin/env python3
"""Guard Home/Power false confidence when schedule and Shelly go offline."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
               "lvgl96-preview-0.115.450-dev.yaml")
OUTAGE = ROOT / "components/usp_outage/outage_client.cpp"
FIXTURE = ROOT / "tests/r43314-offline-confidence450-native.cpp"


def block(source: str, identifier: str) -> str:
    """Extract a single LVGL script so unrelated markers cannot pass QA."""
    marker = f"  - id: {identifier}\n"
    if source.count(marker) != 1:
        raise ValueError(f"Missing or duplicated script {identifier}")
    start = source.index(marker)
    finish = source.find("\n  - id: ", start + len(marker))
    return source[start:] if finish < 0 else source[start:finish]


def require_source(source: str, outage: str) -> None:
    """Bind both screen confidence colors and labels to the exact snapshot."""
    home = block(source, "refresh_dashboard_outage_ui")
    power = block(source, "refresh_outage_ui")
    mains = block(source, "refresh_dashboard_mains_header")
    for marker in (
        "usp_ui_i18n::compact_outage_status(",
        "id(outage_client).schedule_stale(),",
        "id(outage_client).last_fetch_ok(),",
        "background(frame.confirmed, usp_power_timeline::HOME_GREEN)",
    ):
        if marker not in home:
            raise ValueError("Home outage quality guard missing: " + marker)
    for marker in (
        "if (id(outage_client).schedule_stale())",
        "if (!id(outage_client).last_fetch_ok())",
        "background(frame.confirmed, usp_power_timeline::POWER_GREEN)",
    ):
        if marker not in power:
            raise ValueError("Power outage quality guard missing: " + marker)
    if ("id(shelly_em_client).snapshot()" not in mains
            or "usp_mains_header::present(" not in mains
            or "request_refresh()" in mains):
        raise ValueError("Home must display only the cached Shelly state")
    if ("frame.confirmed = this->snapshot_.fetch_ok &&" not in outage
            or "millis() - this->snapshot_.received_ms <= this->stale_after_ms_" not in outage):
        raise ValueError("Outage frame confidence ignores age or fetch state")


def compiled(binary: Path) -> None:
    """Run the exact Home/Power color and i18n policy under UBSan."""
    command = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(ROOT / "include"),
        str(FIXTURE), "-o", str(binary),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=90)
    result = subprocess.run(
        [str(binary)], text=True, capture_output=True, timeout=30)
    if (result.returncode != 0 or
            "R43314_OFFLINE_CONFIDENCE450_NATIVE=PASS" not in result.stdout):
        raise ValueError("Home/Power confidence host policy failed")


def check_mutations(source: str, outage: str) -> int:
    """Reject false-green Home/Power and missing stale/failed-fetch gates."""
    variants = (
        (source.replace("background(frame.confirmed, usp_power_timeline::HOME_GREEN)",
                        "background(frame.valid, usp_power_timeline::HOME_GREEN)"), outage),
        (source.replace("background(frame.confirmed, usp_power_timeline::POWER_GREEN)",
                        "background(frame.valid, usp_power_timeline::POWER_GREEN)"), outage),
        (source.replace("id(outage_client).schedule_stale(),",
                        "false,"), outage),
        (source, outage.replace(
            "frame.confirmed = this->snapshot_.fetch_ok &&",
            "frame.confirmed = true &&")),
    )
    for changed_source, changed_outage in variants:
        try:
            require_source(changed_source, changed_outage)
        except ValueError:
            continue
        raise ValueError("Unsafe stale-state mutant was accepted")
    return len(variants)


def main() -> None:
    """Run source/model checks without any physical display or live RPC."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    before = {name: sha256(path.read_bytes()).hexdigest()
              for name, path in (("yaml", YAML), ("outage", OUTAGE))}
    require_source(YAML.read_text(), OUTAGE.read_text())
    with TemporaryDirectory(prefix="usp-power-stale450-") as folder:
        compiled(Path(folder) / "host")
    mutants = check_mutations(YAML.read_text(), OUTAGE.read_text())
    after = {name: sha256(path.read_bytes()).hexdigest()
             for name, path in (("yaml", YAML), ("outage", OUTAGE))}
    if before != after:
        raise ValueError("Source changed during Power/Outage QA")
    logger.info("R43314_OFFLINE_CONFIDENCE450=PASS mutations={} "
                "source_unchanged=1 no_device_contact=1 ota=0", mutants)


if __name__ == "__main__":
    main()
