#!/usr/bin/env python3
"""Test frozen .453 atomic outage intervals without claiming group/date parity."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import subprocess
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "migrations/outage-date453/components/usp_outage"
RENDERER = ROOT / "components/variants/qr433/usp_outage_segments.h"
FIXTURE = ROOT / "tests/outage_frame"
MANIFEST = ROOT / ("artifacts/review433-outage-date453-20261119/"
                   "frozen-453/build-evidence.json")


def validate_inputs() -> None:
    """Bind the exact deployed C++ and renderer input SHA to frozen .453."""
    pins = json.loads(MANIFEST.read_text())["source_pins"]
    for path in (OVERLAY / "outage_client.cpp", RENDERER):
        name = str(path.relative_to(ROOT))
        if sha256(path.read_bytes()).hexdigest() != pins[name]:
            raise ValueError("R43305 source was changed: " + name)


def native() -> None:
    """Reuse the real one-lock and frame-render tests from temporary inputs."""
    with TemporaryDirectory(prefix="r43305-outage453-") as name:
        stage = Path(name)
        shutil.copy2(OVERLAY / "outage_client.cpp", stage / "outage_client.cpp")
        shutil.copy2(RENDERER, stage / RENDERER.name)
        for item in ("outage-client-frame-native.cpp.in",
                     "outage-render-native.cpp"):
            shutil.copy2(FIXTURE / item, stage / item)
        shutil.copytree(FIXTURE / "shims", stage / "shims")
        result = subprocess.run(
            [sys.executable, str(ROOT / "tests/outage-frame-native.py"),
             "--source-dir", str(stage)],
            cwd=ROOT, capture_output=True, text=True, timeout=90,
        )
        output = result.stdout + result.stderr
        if result.returncode or "R43305_OUTAGE_SNAPSHOT=PASS" not in output:
            raise ValueError("Atomic snapshot test failed: " + output[-900:])
        if "R43305_OUTAGE_RENDER=PASS" not in output:
            raise ValueError("Single-frame renderer test failed")


def unfinished_group_date() -> None:
    """Keep group/date labels open until they share the same snapshot."""
    code = (OVERLAY / "outage_client.cpp").read_text()
    header = (OVERLAY / "outage_client.h").read_text()
    start = header.index("struct TodaySlotFrame {")
    end = header.index("TodaySlotFrame today_slot_frame() const;", start)
    frame = header[start:end]
    if "group" in frame or "date" in frame:
        raise ValueError("Frame contract changed; reassess group/date QA")
    if "std::scoped_lock lock(this->group_mutex_, this->state_mutex_);" not in code:
        raise ValueError("Group transition lock missing")


def main() -> None:
    """Verify only interval atomicity, never grant full physical acceptance."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    validate_inputs()
    native()
    unfinished_group_date()
    logger.info("R43305_OUTAGE453_NATIVE=PARTIAL_PASS "
                "concurrent=10000 render_one_frame=PASS "
                "group_date_same_frame=OPEN ota=0")


if __name__ == "__main__":
    main()
