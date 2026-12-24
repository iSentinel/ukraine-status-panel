#!/usr/bin/env python3
"""Check .450 Shelly power-loss fail-closed UI without device connections."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / "components/usp_shelly_pro3em_edge"
HELPER = EDGE / "pro3em_freshness.h"
SOURCE = EDGE / "shelly_pro3em_client.cpp"
STATUS = ROOT / "include/usp_pro3em_health_448.h"
CASE = ROOT / "tests/shelly-pro3em-powerloss450-native.cpp"
YAML = ROOT / ("firmware/ukraine-status-panel-pro3em-warning-"
               "lvgl96-preview-0.115.450-dev.yaml")


def require_source(source: str) -> None:
    """Require snapshot stale data to vanish for every physical phase."""
    markers = (
        "if (result.complete &&",
        "!sample_is_fresh(millis(), result.last_success_ms, 20000,",
        "network::is_connected()))",
        "result.complete = false;",
        "result.reachable = false;",
        "result.model_verified = false;",
        "result.channels = {};",
        "this->last_ui_fresh_.exchange(fresh)",
        "should_notify_ui(pending, previous, fresh)",
        "if (generation != this->config_generation_) return;",
    )
    for marker in markers:
        if marker not in source:
            raise ValueError("Shelly offline guard missing: " + marker)


def require_yaml(text: str) -> None:
    """Pin offline update and all three independent Web voltage fields."""
    for index in range(3):
        name = f"id: web_shelly_ch{index}_voltage\n"
        if text.count(name) != 1:
            raise ValueError("Missing three-phase Web voltage: " + name)
        fragment = text.split(name, 1)[1].split(
            "  - platform: template", 1)[0]
        for marker in (f"id(shelly_em_client).channel({index});",
                       "return c.valid ? c.voltage : NAN;"):
            if marker not in fragment:
                raise ValueError("Stale Web voltage not hidden: " + marker)
    for marker in (
        "usp_shelly_pro3em_edge:",
        "  on_update:\n    then:\n      - script.execute: refresh_shelly_power_ui",
        'status = "SHELLY OFFLINE";',
        'detail = id(ui_language) == 0 ? "Пристрій недоступний"',
    ):
        if marker not in text:
            raise ValueError("Missing offline LCD update: " + marker)


def compiled(include: Path, location: Path) -> bool:
    """Run a sanitizer-backed test of production freshness and UI headers."""
    command = [
        shutil.which("g++") or "g++", "-std=c++17", "-O1",
        "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", "-I", str(include),
        "-I", str(ROOT / "include"), str(CASE), "-o", str(location),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=90)
    process = subprocess.run(
        [str(location)], capture_output=True, text=True, timeout=30)
    return (process.returncode == 0 and
            "PRO3EM_POWERLOSS450_NATIVE=PASS" in process.stdout)


def check_mutations(folder: Path, text: str) -> int:
    """Reject stale data and lost-offline-edge mutations at runtime."""
    cases = (
        ("return network_online && limit_ms > 0 &&",
         "return (network_online || limit_ms > 0) && limit_ms > 0 &&"),
        ("return pending || previous_fresh != current_fresh;",
         "return pending || (!previous_fresh && current_fresh);"),
    )
    for index, (before, after) in enumerate(cases):
        if text.count(before) != 1:
            raise ValueError("Mutation source is no longer exact")
        copy = folder / f"mutation-{index}"
        copy.mkdir()
        (copy / HELPER.name).write_text(text.replace(before, after))
        if compiled(copy, copy / "negative"):
            raise ValueError("Broken outage model passed native QA")
    return len(cases)


def main() -> None:
    """Validate immutable .450 source plus negative host-only outage paths."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    before = {name: sha256(path.read_bytes()).hexdigest()
              for name, path in (("cpp", SOURCE), ("header", HELPER),
                                 ("status", STATUS), ("yaml", YAML))}
    require_source(SOURCE.read_text())
    require_yaml(YAML.read_text())
    with TemporaryDirectory(prefix="usp-pro3em-outage450-") as temporary:
        folder = Path(temporary)
        if not compiled(EDGE, folder / "good"):
            raise ValueError("Real Pro3EM headers failed outage QA")
        mutations = check_mutations(folder, HELPER.read_text())
    after = {name: sha256(path.read_bytes()).hexdigest()
             for name, path in (("cpp", SOURCE), ("header", HELPER),
                                ("status", STATUS), ("yaml", YAML))}
    if before != after:
        raise ValueError("Checked source changed during QA")
    logger.info("PRO3EM_POWERLOSS450_NATIVE=PASS mutations={} "
                "source_unchanged=1 no_device_contact=1 ota=0", mutations)


if __name__ == "__main__":
    main()
