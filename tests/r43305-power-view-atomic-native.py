#!/usr/bin/env python3
"""Test an isolated atomic Power view against real .453 production source."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "migrations/outage-date453/components/usp_outage"
STAGING = ROOT / "migrations/r43305-power-view/components/usp_outage"
MANIFEST = ROOT / ("artifacts/review433-outage-date453-20261119/"
                   "frozen-453/build-evidence.json")
FIXTURE = ROOT / "tests/r43305-power-view-atomic-native.cpp.in"


def source_contract() -> str:
    """Reject changes beyond the isolated method, declaration and struct."""
    pins = json.loads(MANIFEST.read_text())["source_pins"]
    for file in ORIGINAL.iterdir():
        if not file.is_file():
            continue
        expected = pins[str(file.relative_to(ROOT))]
        if sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen .453 original component changed")
        if file.name not in ("outage_client.h", "outage_client.cpp"):
            if (STAGING / file.name).read_bytes() != file.read_bytes():
                raise ValueError("Unreviewed staged file drift: " + file.name)
    old_cpp = (ORIGINAL / "outage_client.cpp").read_text()
    source = (STAGING / "outage_client.cpp").read_text()
    start = source.index(
        "OutageClient::PowerViewFrame OutageClient::power_view_frame() const {")
    end = source.index("size_t OutageClient::today_slot_count() const", start)
    method = source[start:end]
    if source.replace(method, "") != old_cpp:
        raise ValueError("Unreviewed staged CPP changes")
    header = (STAGING / "outage_client.h").read_text()
    begin = header.index("  /** Single owner-consistent Power group")
    finish = header.index("  TodaySlotFrame today_slot_frame() const;", begin)
    if header[:begin] + header[finish:] != (ORIGINAL / "outage_client.h").read_text():
        raise ValueError("Unreviewed staged header changes")
    if method.count("std::scoped_lock lock(this->group_mutex_, this->state_mutex_);") != 1:
        raise ValueError("Power view lacks its atomic lock pair")
    return method


def execute(method: str) -> str:
    """Use actual staged C++ method with strict sanitizer and no LVGL device."""
    with TemporaryDirectory(prefix="r43305-power-view-") as folder:
        root = Path(folder)
        code = root / "power_view.cpp"
        code.write_text(FIXTURE.read_text().replace("@METHOD@", method))
        binary = root / "power_view"
        command = [
            shutil.which("g++") or "g++", "-std=c++17",
            "-O1", "-Wall", "-Wextra", "-Werror", "-pthread",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            str(code), "-o", str(binary),
        ]
        subprocess.run(command, capture_output=True, check=True, timeout=90)
        result = subprocess.run([str(binary)], capture_output=True,
                                text=True, timeout=40)
        if result.returncode:
            raise RuntimeError("Atomic Power view failed: " + result.stderr[-1100:])
        return result.stdout


def main() -> None:
    """Keep staged API proof separate from the actual .454/YAML UI consumers."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    output = execute(source_contract())
    if "R43305_POWER_VIEW_NATIVE=PASS" not in output:
        raise ValueError("Power view coverage incomplete")
    logger.info("R43305_STAGED_POWER_VIEW=HOST_PASS "
                "writer=20000 reader=20000 physical=NO_GO "
                "frozen453_yaml=UNCHANGED ota=0")


if __name__ == "__main__":
    main()
