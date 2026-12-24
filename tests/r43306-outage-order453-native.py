#!/usr/bin/env python3
"""Run ordered, overlapping and overflow schedule tests on exact .453 C++."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from loguru import logger


ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "migrations/outage-date453/components/usp_outage"
SOURCE = OVERLAY / "outage_client.cpp"
FROZEN = ROOT / ("artifacts/review433-outage-date453-20261119/"
                 "frozen-453/build-evidence.json")
FIXTURE = ROOT / "tests/outage_order/outage-order-native.cpp.in"


def pinned() -> None:
    """Ensure only the .453 compiled outage component is used in this QA."""
    expected = json.loads(FROZEN.read_text())["source_pins"]
    name = str(SOURCE.relative_to(ROOT))
    if sha256(SOURCE.read_bytes()).hexdigest() != expected[name]:
        raise ValueError("Outage .453 source SHA mismatch")
    if "if (date_chars != 10) return false;" not in SOURCE.read_text():
        raise ValueError("Outage .453 calendar guard missing")


def execute() -> None:
    """Use the original native parser suite with isolated real overlay."""
    with TemporaryDirectory(prefix="r43306-order453-") as folder:
        path = Path(folder)
        shutil.copy2(SOURCE, path / "outage_client.cpp")
        shutil.copy2(FIXTURE, path / FIXTURE.name)
        run = subprocess.run(
            [sys.executable, str(ROOT / "tests/outage-order-native.py"),
             "--source-dir", str(path)],
            cwd=ROOT, capture_output=True, text=True, timeout=90,
        )
        output = run.stdout + run.stderr
        if run.returncode or "R43306_OUTAGE_ORDER=PASS" not in output:
            raise ValueError("Pinned .453 order suite failed: " + output[-900:])


def main() -> None:
    """Reject bad order/overlap/overflow without firmware or API calls."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    pinned()
    execute()
    logger.info("R43306_OUTAGE_ORDER453=PASS strict_order=1 "
                "overlap_reject=1 capacity_reject=1 "
                "mirror_week_atomic=1 ota=0")


if __name__ == "__main__":
    main()
