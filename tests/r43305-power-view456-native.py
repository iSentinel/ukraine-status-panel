#!/usr/bin/env python3
"""Test isolated .456 PowerViewFrame with exact scoped source changes."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "migrations/r43305-power-view/components/usp_outage"
STAGE = ROOT / "migrations/r43305-power-view456/components/usp_outage"
FIXTURE = ROOT / "tests/r43305-power-view456-native.cpp.in"
PINS = {
    "outage_client.cpp": "99915598f48ccde8daa23f8cd804ea2d9aa0ef120b8242f49f2247fbb37a3d04",
    "outage_client.h": "4ae595b354db9dce119acd3b4fc9cc733562d912d3b8c51ccd9c534ad1e8a378",
}


def source() -> str:
    """Keep original Home .455 source unmodified and only two staged deltas."""
    for file in PARENT.iterdir():
        if not file.is_file():
            continue
        counterpart = STAGE / file.name
        if file.name in PINS:
            if sha256(file.read_bytes()).hexdigest() != PINS[file.name]:
                raise ValueError("Prior Home source drifted")
        elif file.read_bytes() != counterpart.read_bytes():
            raise ValueError("Unexpected C++ overlay fork change")
    cpp = (STAGE / "outage_client.cpp").read_text()
    start = cpp.index(
        "OutageClient::PowerViewFrame OutageClient::power_view_frame() const {")
    end = cpp.index("size_t OutageClient::today_slot_count() const", start)
    method = cpp[start:end]
    if ("std::scoped_lock lock(this->group_mutex_, this->state_mutex_);" not in method
            or "view.today_definite_minutes = outage_minutes_" not in method
            or "view.tomorrow_definite_minutes = outage_minutes_" not in method):
        raise ValueError("Staged Power source not atomically connected")
    return method


def native(method: str) -> None:
    """Exercise real extracted C++ under address/undefined sanitizers."""
    with TemporaryDirectory(prefix="r43305-view456-") as name:
        folder = Path(name)
        code = folder / "frame.cpp"
        code.write_text(FIXTURE.read_text().replace("@METHOD@", method))
        binary = folder / "frame"
        command = [shutil.which("g++") or "g++", "-std=c++17", "-O1",
                   "-Wall", "-Wextra", "-Werror", "-pthread",
                   "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                   str(code), "-o", str(binary)]
        subprocess.run(command, capture_output=True, check=True, timeout=90)
        run = subprocess.run([str(binary)], capture_output=True,
                             text=True, timeout=45)
        if run.returncode or "R43305_POWER_VIEW_NATIVE=PASS" not in run.stdout:
            raise ValueError("Power view concurrent test failed: " + run.stderr[-800:])


def main() -> None:
    """Require coherent group/date/minute totals before new YAML is authored."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    native(source())
    logger.info("R43305_POWER_VIEW456_NATIVE=PASS"
                " writers=20000 readers=20000"
                " today_minutes=60 tomorrow_minutes=90 ota=0")


if __name__ == "__main__":
    main()
